from . import SoftTimeLimitExceeded, os, datetime, LLMSherpaFileLoader, shared_task, PdfReader, PdfWriter, asyncio, worker_process_shutdown, urljoin, urlparse, BeautifulSoup, Options, By, WebDriverWait, EC
import json
import traceback
from django.conf import settings
from projects.models import DataChunkProcess, DataSource, Project
from accounts.models import Profile
from progpt_backend.celery import QueueType
from projects.const import CrawlingState
from progpt_backend.aws import S3
from progpt_backend.exceptions import PlanContentLimitExceededException
from progpt_backend.utils import log
import boto3
from celery.exceptions import TimeLimitExceeded, WorkerLostError
import requests
from enum import Enum

from .utils import (
    extract_suburls,
    sanitize_url,
    destructure_loaded_texts,
    download_file,
    get_file_extension,
    create_data_source_dir,
    get_datasource_chunk_path,
    get_datasource_instance_path,
    create_driver,
    wait,
    mark_ready,
    check_valid_url,
    Crawl4AIClient,
    delete_all_chunk_processes,
)
from .const import PDF_PARSER_URL
from .load_and_split import load_and_split_pdf_text
from .embeddings import delete_embeddings
from .processing import DataProcessing
from .crawler import Crawler

s3_instance = S3()


class LambdaEvent(Enum):
    CRAWLER = "crawler"
    RECRAWLER = "recrawler"
    Q2 = "q2"
    SUMMARY_GENERATION = "generate_summary"


def trigger_lambda(event_type: LambdaEvent, data_source_id, **kwargs):
    try:
        print('📤 Sending to SQS for Lambda processing...')

        # if settings.ENVIRONMENT == 'local':
        #     print('Skipping SQS message sending in local environment.')
        #     print(f'event_type: {event_type}, data_source_id: {data_source_id}, kwargs: {kwargs}')
        #     return
        sqs_client = boto3.client('sqs', region_name=settings.AWS_S3_REGION_NAME)
        payload = None
        if event_type == LambdaEvent.Q2:
            chunk_id = kwargs.get("chunk_id", None)
            payload = {
                "data_source_id": data_source_id,
                "chunk_id": chunk_id,
            }
            sqs_client.send_message(
                QueueUrl=settings.Q2_CRAWLER_SQS,
                MessageBody=json.dumps(payload),
            )
        elif event_type == LambdaEvent.SUMMARY_GENERATION:
            conversation_id = kwargs.get("conversation_id", None)
            generate_summary = kwargs.get("generate_summary", True)
            if not conversation_id:
                raise ValueError("conversation_id is required for SUMMARY_GENERATION event type")
            payload = {
                "event_type": event_type.value,
                "conversation_id": str(conversation_id),
                "generate_summary": generate_summary,
            }
            sqs_client.send_message(
                QueueUrl=settings.Q1_PREPROCESSING_SQS,
                MessageBody=json.dumps(payload),
            )
        else:
            data_source = DataSource.objects.get(pk=data_source_id)

            payload = {
                "event_type": event_type.value,
                "data_src_id": data_source.id,
                "meta": {
                    "user": getattr(getattr(data_source, "user", None), "username", None),
                    "project": getattr(getattr(data_source, "project", None), "name", None),
                    "data_source": getattr(data_source, "name", None),
                },
            }
            if data_source.type == DataSource.File_Attachment:
                conversation_id = kwargs.get("conversation_id", None)
                payload["conversation_id"] = str(conversation_id)
                print(f'File attachment, conversation_id: {conversation_id}')
            if settings.ENVIRONMENT == 'local':
                print(f"send in SQS Queue: {payload}")
                return
            sqs_client.send_message(
                QueueUrl=settings.Q1_PREPROCESSING_SQS,
                MessageBody=json.dumps(payload),
            )

        print(f'✅✅ Successfully sent to SQS for Lambda processing. payload = {payload}')

    except Exception as e:
        # print(f'❌ Error sending message to SQS: {str(e)}')
        print(traceback.format_exc())
        print(f"❌ Error sending message to SQS: {str(e)}")
        raise


class InitializeFileProcessing:

    def initiate_q2_process(
        self,
        data_source_instance: DataSource,
        chunk_index=None,
        filename=None,
        start_page=None,
        end_page=None,
    ):
        file_path = get_datasource_instance_path(data_source_instance=data_source_instance)
        if filename and bool(chunk_index):
            file_path = get_datasource_chunk_path(data_source_instance, filename=filename)

        chunk_process = DataChunkProcess(
            name=filename if filename else data_source_instance.name,
            data_source=data_source_instance,
            chunk_index=chunk_index,
            start_page=start_page,
            end_page=end_page,
            data_url=file_path,
            status=DataChunkProcess.PENDING,
        )
        chunk_process.save()

        q2_process.delay(chunk_process.pk)

    def process_file(self, data_instance: DataSource):
        file_path = None
        if data_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
            file_path = download_file(data_instance)
        if data_instance.type in [DataSource.OneDrive, DataSource.GoogleDrive]:
            file_path = data_instance.data_url

        file_extension = get_file_extension(file_path)
        if file_extension == '.pdf':
            data_source_dir = create_data_source_dir(data_instance)
            file_path = get_datasource_instance_path(data_instance)
            reader = PdfReader(file_path)
            total_pages = len(reader.pages)
            start_page = 0
            chunk_index = 1
            chunk_size = 10

            while start_page < total_pages:
                end_page = min(start_page + chunk_size, total_pages)
                writer = PdfWriter()
                cfn = f"{data_instance.pk}-[{start_page}-{end_page}]-{total_pages}.pdf"

                for page_num in range(start_page, end_page):
                    writer.add_page(reader.pages[page_num])

                chunk_file_path = os.path.join(data_source_dir, cfn)
                with open(chunk_file_path, "wb") as chunk_file:
                    writer.write(chunk_file)

                self.initiate_q2_process(
                    data_source_instance=data_instance,
                    filename=cfn,
                    chunk_index=chunk_index,
                    start_page=start_page,
                    end_page=end_page,
                )

                start_page = end_page
                chunk_index += 1
        else:
            self.initiate_q2_process(data_source_instance=data_instance, chunk_index=0)

    def process_weburl(self, data_instance: DataSource, limit_of_suburls: str):
        print(data_instance.times_crawled)
        if data_instance.times_crawled >= 1:
            delete_all_chunk_processes(data_instance)
        first_data_chunk_process, _ = DataChunkProcess.objects.get_or_create(data_source=data_instance, data_url=data_instance.data_url, name=data_instance.data_url, defaults={"status": DataChunkProcess.PENDING})
        q3_process.delay(first_data_chunk_process.pk, limit_of_suburls, data_instance.is_fetch_attachments_enabled)

    def process_sitemap(self, data_instance: DataSource, limit_of_suburls: str, sitemap_urls):
        # if data_instance.times_crawled >= 1:
        #     DataChunkProcess.objects.filter(data_source=data_instance).update(status=DataChunkProcess.PENDING)
        # crawler = Crawler(data_source_instance=data_instance, limit=int(limit_of_suburls), sitemap=True, sitemap_urls=sitemap_urls)
        # crawler.crawl()
        try:
            file_extensions = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar', '.jpg')

            if data_instance.times_crawled >= 1:
                delete_all_chunk_processes(data_instance)

            chunk_instances = []
            unique_urls = set()

            if sitemap_urls:
                for url in sitemap_urls:
                    if url not in unique_urls:
                        chunk_instances.append(DataChunkProcess(data_source=data_instance, data_url=url, name=url, status=DataChunkProcess.PENDING))
                        unique_urls.add(url)
            else:
                response = requests.get(data_instance.data_url)
                soup = BeautifulSoup(response.content, "xml")

                for count, loc in enumerate(soup.find_all("loc"), start=1):
                    # if count <= int(limit_of_suburls):
                    if loc.text not in unique_urls:
                        chunk_instances.append(DataChunkProcess(data_source=data_instance, data_url=loc.text, name=loc.text, status=DataChunkProcess.PENDING))
                        unique_urls.add(loc.text)

            if chunk_instances:
                DataChunkProcess.objects.bulk_create(chunk_instances)

            for process_instance in DataChunkProcess.objects.filter(data_source=data_instance):
                try:
                    if process_instance.status != DataChunkProcess.PENDING:
                        continue
                    process_instance.status = DataChunkProcess.IN_PROGRESS
                    process_instance.save()
                    data_instance.times_crawled = int(data_instance.times_crawled) + 1
                    data_instance.save()

                    if DataChunkProcess.objects.filter(data_source=process_instance.data_source, status=DataChunkProcess.CRAWLED).count() > int(limit_of_suburls):
                        process_instance.status = DataChunkProcess.SKIPPED
                        process_instance.save()
                        DataChunkProcess.objects.filter(data_source=process_instance.data_source, status=DataChunkProcess.PENDING).update(status=DataChunkProcess.SKIPPED)
                        return

                    url = process_instance.data_url
                    cleaned_url = sanitize_url(url)

                    is_valid_url = check_valid_url(cleaned_url)

                    if not is_valid_url:
                        process_instance.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
                        process_instance.status = DataChunkProcess.ERROR
                        process_instance.save()
                        print("is not valid url")
                        continue

                    if url.lower().endswith(file_extensions):
                        process_instance.delete()
                        continue

                    client = Crawl4AIClient.get_instance()

                    try:
                        html_for_embeddings = client.crawl(url)
                        wait(seconds=1)  # Allow dynamic content to load
                    except Exception as e:
                        print(f"Error accessing {url}: {e}")
                        html_for_embeddings = ""
                        process_instance.status = DataChunkProcess.ERROR
                        process_instance.error = f"Error accessing {url}: {e}"
                        process_instance.save()
                        raise

                    texts = DataProcessing.process_url(process_instance=process_instance, html_data=html_for_embeddings)
                    process_instance.result_data = destructure_loaded_texts(texts)
                    process_instance.status = DataChunkProcess.CRAWLED
                    process_instance.website_response_status = DataChunkProcess.STATUS_200_OK
                    process_instance.save()
                    print(f"Processed {url}: record updated.")

                except DataChunkProcess.DoesNotExist:
                    print(
                        f'🛑🛑 sitemap::DataChunkProcess.DoesNotExist  At end   does not exist. Hence passing. {traceback.format_exc()}',
                    )

                    return
                except DataSource.DoesNotExist:
                    print(
                        f'🛑🛑 sitemap::DataSource.DoesNotExist  At end   does not exist. Hence passing. {traceback.format_exc()}',
                    )

                    print('DataChunkProcess does not exist. Hence passing.')
                    continue
                except DataSource.DoesNotExist:
                    print('DataSource does not exist. Hence passing.')
                    return

        except Exception as e:
            print(
                f'🛑🛑 sitemap::DataSource.DoesNotExist  At end   does not exist. Hence passing.{e}  {traceback.format_exc()}',
            )

            print(f"Exception while processing sitemap {e}")
        finally:
            pending_count = DataChunkProcess.objects.filter(data_source=data_instance, status__in=[DataChunkProcess.PENDING, DataChunkProcess.IN_PROGRESS]).count()
            log(f'pending_count => {pending_count}')
            if pending_count == 0:
                mark_ready(data_instance, limit_of_suburls)


@shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=0, acks_late=True)
def q1_process(self, data_source_id, **kwargs):
    initiate = InitializeFileProcessing()
    data_instance = None
    try:
        data_instance = DataSource.objects.get(pk=data_source_id)

        if data_instance.user.username in {'nitin.singh@habilelabs.io', 'shreyansh@habilelabs.io'}:
            try:
                if settings.ENVIRONMENT == 'local':
                    return
                print('📤 Sending to SQS for Lambda processing...')

                # Initialize SQS client
                preprocessing_sqs_queue = boto3.client('sqs', region_name=settings.AWS_S3_REGION_NAME)

                # Send message
                print('---', settings.Q1_PREPROCESSING_SQS, data_source_id)
                payload = {"data_src_id": data_source_id, "event_type": "crawler", "meta": {"user": "nitin.singh@habilelabs.io", "project": data_instance.project.name, "data_source": data_instance.name}}

                print("sending JSON →", json.dumps(payload))
                preprocessing_sqs_queue.send_message(
                    QueueUrl=settings.Q1_PREPROCESSING_SQS,
                    MessageBody=json.dumps(payload),
                )

                print('✅✅ Successfully sent to SQS for Lambda processing.')
            except Exception as e:
                traceback.print_exc()
                print(f'❌ Error sending to SQS: {e}')
            finally:
                # return
                print('completed')

        # Return statement (presumably exiting the function early)

        billing_instance_id = kwargs.pop('billing_instance_id', None)
        # print(billing_instance_id, kwargs)
        sitemap_urls = kwargs.pop('sitemap_urls', [])
        if billing_instance_id:
            billing_instance = Profile.objects.get(id=billing_instance_id)
            # print(billing_instance)
            plan_details = billing_instance.subscription
            if int(plan_details.allowed_no_of_content) <= int(billing_instance.no_of_content):
                raise PlanContentLimitExceededException("You have reached the word limit of your plan. Upgrade to add more resources.")
        if data_instance.crawled_status != DataSource.IN_PROGRESS or data_instance.crawled_status == DataSource.ERROR:
            data_instance.crawled_status = DataSource.IN_PROGRESS
            data_instance.crawl_start_time = datetime.now()
            data_instance.save()

            if data_instance.times_crawled >= 1:
                delete_embeddings(source_instance=data_instance)

            # For files
            if data_instance.type in [DataSource.Uploads, DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
                initiate.process_file(data_instance=data_instance)
            elif data_instance.type == DataSource.WebURL:
                initiate.process_weburl(data_instance=data_instance, limit_of_suburls=plan_details.allowed_no_of_suburls)
                # initiate.start_url_processing(data_instance=data_instance)
            elif data_instance.type == DataSource.SiteMap:
                initiate.process_sitemap(data_instance=data_instance, limit_of_suburls=plan_details.allowed_no_of_suburls, sitemap_urls=sitemap_urls)

            # For URLs

            # For confluence
        else:
            print('File is either being crawled or ')
    except DataSource.DoesNotExist:
        print('DataSource does not exist. Hence passing.')
    except PlanContentLimitExceededException as e:
        print(f'Error::\n projects.llm.q1_process: {str(e)}')
        data_instance.crawled_status = DataSource.ERROR
        data_instance.save()
    except Exception as error:
        print('Error in projects.llm.process_files', error)
        if not isinstance(error, PlanContentLimitExceededException) and self.request.retries < self.max_retries:
            self.retry(exc=error, countdown=10)
        else:
            data_instance.crawled_status = DataSource.ERROR
            data_instance.save()


@shared_task(bind=True, queue=QueueType.CHUNK.value, acks_late=True, soft_time_limit=290, time_limit=300, autoretry_for=(SoftTimeLimitExceeded, TimeLimitExceeded, WorkerLostError, Exception), max_retries=0, default_retry_delay=2)
def q2_process(self, data_chunk_process_id):
    try:
        process_instance = DataChunkProcess.objects.get(pk=data_chunk_process_id)
        if process_instance.status != DataChunkProcess.IN_PROGRESS:
            process_instance.status = DataChunkProcess.IN_PROGRESS
            process_instance.save()
            print(f'---- starting data processing for pages = [{process_instance.start_page}, {process_instance.end_page}] ----')
            retries = 0
            while retries < 100:
                try:
                    print(f'--- retrying start {retries}')
                    texts = DataProcessing.process_file(process_instance=process_instance)
                    print('-- text done')
                    process_instance.result_data = destructure_loaded_texts(texts)
                    process_instance.status = DataChunkProcess.READY
                    process_instance.save()
                    print(f'-- ✅✅✅✅✅ done, {process_instance.name}')
                    break
                except Exception as e:
                    retries += 1
            print(f'>>>> ending data processing for pages = [{process_instance.start_page}, {process_instance.end_page}] <<<<')

    except DataChunkProcess.DoesNotExist:
        print('DataChunkProcess does not exist. Hence passing.')
        pass

    except Exception as error:
        if self.request.retries < self.max_retries:
            self.retry(exc=error, countdown=10)
        else:
            process_instance.status = DataChunkProcess.ERROR
            process_instance.error = error.__str__()
            process_instance.save()
            process_instance.data_source.error_message = str(error)
            process_instance.data_source.save()


@shared_task(bind=True, queue=QueueType.CRAWLER.value, acks_late=True, autoretry_for=(SoftTimeLimitExceeded, TimeLimitExceeded, WorkerLostError, Exception), max_retries=0, default_retry_delay=2, retry_backoff=True, retry_backoff_max=600)
def q3_process(self, data_chunk_process_id, limit_of_suburls, should_process_suburls=True):
    print('🚀🚀 --- starting q3_process ---')
    allowed_pages = int(limit_of_suburls)
    process_instance = None
    try:
        process_instance = DataChunkProcess.objects.get(pk=data_chunk_process_id)
        if process_instance.status != DataChunkProcess.PENDING:
            return
        process_instance.status = DataChunkProcess.IN_PROGRESS
        process_instance.save()
        data_instance = DataSource.objects.get(pk=process_instance.data_source.pk)
        data_instance.times_crawled = int(data_instance.times_crawled) + 1
        data_instance.save()
        file_extensions = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar', '.jpg')

        if DataChunkProcess.objects.filter(data_source=process_instance.data_source, status=DataChunkProcess.CRAWLED).count() > allowed_pages:
            process_instance.status = DataChunkProcess.SKIPPED
            process_instance.save()
            DataChunkProcess.objects.filter(data_source=process_instance.data_source, status=DataChunkProcess.PENDING).update(status=DataChunkProcess.SKIPPED)
            return

        url = process_instance.data_url
        cleaned_url = sanitize_url(url)

        is_valid_url = check_valid_url(cleaned_url)

        if not is_valid_url:
            process_instance.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
            process_instance.status = DataChunkProcess.ERROR
            process_instance.save()
            print("is not valid url")
            return

        if url.lower().endswith(file_extensions):
            process_instance.delete()
            return

        client = Crawl4AIClient.get_instance()

        try:
            html_for_embeddings = client.crawl(url)
            wait(seconds=1)  # Allow dynamic content to load
        except Exception as e:
            print(f"Error accessing {url}: {e}")
            html_for_embeddings = ""
            process_instance.status = DataChunkProcess.ERROR
            process_instance.error = f"Error accessing {url}: {e}"
            process_instance.save()
            raise
        finally:
            html_data = html_for_embeddings

        # try:
        # driver = create_driver()
        #     driver.get(url)
        #     WebDriverWait(driver=driver, timeout=10).until(EC.presence_of_element_located((By.TAG_NAME, "a")))
        #     html_data = driver.page_source
        # except:
        #     html_data = html_for_embeddings
        # finally:
        #     driver.quit()

        discovered_urls = extract_suburls(html_data=html_data, base_url=url)

        texts = DataProcessing.process_url(process_instance=process_instance, html_data=html_for_embeddings)
        process_instance.result_data = destructure_loaded_texts(texts)
        process_instance.sub_urls = discovered_urls
        process_instance.status = DataChunkProcess.CRAWLED
        process_instance.website_response_status = DataChunkProcess.STATUS_200_OK
        process_instance.save()
        print(f"Processed {url}: record updated.")

        if should_process_suburls:
            if DataChunkProcess.objects.filter(data_source=process_instance.data_source).count() < allowed_pages * 2:
                for new_url in discovered_urls[:50]:
                    if not DataChunkProcess.objects.filter(data_source=process_instance.data_source, data_url=new_url).exists():
                        if DataChunkProcess.objects.filter(data_source=process_instance.data_source, status=DataChunkProcess.CRAWLED).count() < allowed_pages:
                            new_data_chunk_process = DataChunkProcess.objects.create(data_source=process_instance.data_source, data_url=new_url, name=new_url, status=DataChunkProcess.PENDING)
                            # Schedule new task only if the limit is still not reached.
                            q3_process.delay(new_data_chunk_process.pk, limit_of_suburls)

    except DataChunkProcess.DoesNotExist:
        print('🛑🛑 DataChunkProcess does not exist. Hence passing.')
        return
    except DataSource.DoesNotExist:
        print('🛑🛑 datasource  does not exist. Hence passing.')
        return

    except Exception as error:
        print(
            f'🛑🛑 datasource  does not exist. Hence passing. {traceback.format_exc()}',
        )
        if self.request.retries < self.max_retries:
            self.retry(exc=error, countdown=20)
        else:
            delete_all_chunk_processes(process_instance.data_source)
        print(
            f'🛑🛑 At end datasource  does not exist. Hence passing. {traceback.format_exc()}',
        )
        print(f'self.request.retries => {self.request.retries}, self.max_retries => {self.max_retries}')
    finally:
        try:
            if process_instance is not None:
                pending_count = DataChunkProcess.objects.filter(data_source=process_instance.data_source, status__in=[DataChunkProcess.PENDING, DataChunkProcess.IN_PROGRESS]).count()
                log(f'pending_count => {pending_count}')
                if pending_count == 0:
                    mark_ready(process_instance.data_source, limit_of_suburls)

            if client:
                client.shutdown()
        except Exception as e:
            pass


@worker_process_shutdown.connect
def on_worker_shutdown(**kwargs):
    """
    This runs when the worker process is about to exit.
    It will stop the AsyncWebCrawler and tear down its event‐loop thread.
    """
    client = Crawl4AIClient._instance
    if client:
        client.shutdown()
        client.kill_orphans()
