from progpt_backend.common_langcain_qa import generate_embeddings, database_generate_embedding
from projects.models import EventLog, DataSource, Project, ProjectSetting
from accounts.models import Profile
from datetime import datetime
from celery import shared_task
from django.contrib.auth.models import User
from progpt_backend.celery import QueueType
from progpt_backend.exceptions import PlanContentLimitExceededException


@shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=3, acks_late=True)
def generate_url_confluence_embeddings(self, input, project_id, profile_id, data_source_id, user):
    request_user = User.objects.get(email=user)
    project_name_instance = Project.objects.get(id=project_id)
    url_instance = None
    file_crawl_status = False
    try:
        url_instance = DataSource.objects.get(pk=data_source_id)
        bill_instance = Profile.objects.get(pk=profile_id)
        plan_details = bill_instance.subscription

        if int(plan_details.allowed_no_of_content) <= int(bill_instance.no_of_content):
            raise PlanContentLimitExceededException("You have reached the word limit of your plan. Upgrade to add more resources.")
        if url_instance.type == DataSource.WebURL:
            file_crawl_status, file_index_status, words_used = generate_embeddings(
                data_source=url_instance,
                urls=input,
                persist_directory=str(url_instance.project),
                project=project_name_instance,
            )
        elif url_instance.type == DataSource.Confluence:
            file_crawl_status, file_index_status, words_used = generate_embeddings(
                data_source=url_instance,
                config=input,
                persist_directory=str(url_instance.project),
                project=project_name_instance,
            )
        elif url_instance.type == DataSource.Database:
            db_instance = url_instance
            file_crawl_status, file_index_status, words_used = database_generate_embedding(
                db_instance=db_instance,
                config=None,
                persist_directory=str(url_instance.project),
                data_source=url_instance,
                project=project_name_instance,
            )
        else:
            print('Type of document doest exist')

        bill_instance.no_of_content = int(bill_instance.no_of_content) + int(words_used)
        bill_instance.save()
        project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
        project_setting_instance.content_count += int(words_used)
        project_setting_instance.save()
        url_instance.crawled_status = DataSource.OK if file_crawl_status else DataSource.ERROR
        url_instance.save()
        if file_crawl_status:
            event_instance = EventLog(
                data_source=url_instance,
                project=project_name_instance,
                event_type='crawled',
                created_at=datetime.now(),
                updated_at=datetime.now(),
                user=request_user,
                message=f'{url_instance.data_url} was integrated',
            )
        event_instance.save()
    except DataSource.DoesNotExist:
        print('DataSource does not exist. Hence passing.')
    except PlanContentLimitExceededException as e:
        print(f'Error: projects.llm.generate_url_confluence_embeddings: {str(e)}')
        url_instance.crawled_status = DataSource.ERROR
        url_instance.save()
    except Exception as e:
        print(f'Error in embeddings Url {e}')
        if self.request.retries == 3:
            url_instance.crawled_status = DataSource.ERROR
            url_instance.save()
            if not file_crawl_status:
                event_instance = EventLog(
                    data_source=url_instance,
                    project=project_name_instance,
                    event_type='Error',
                    created_at=datetime.now(),
                    user=request_user,
                    message=f'{url_instance.data_url} integration failed',
                )
                event_instance.save()

        self.retry(exc=e, countdown=10)
