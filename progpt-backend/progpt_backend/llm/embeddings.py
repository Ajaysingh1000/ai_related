from . import psycopg2, PGVector, datetime, shared_task, Document
from openai import RateLimitError, OpenAIError

from projects.models import DataChunkProcess, DataSource, ProjectSetting, Project
from projects.const import CrawlingState
from accounts.models import Profile
from progpt_backend.utils import log
from typing import Union
from progpt_backend.utils import log_event
from progpt_backend.celery import QueueType

from .utils import embedding_object, tokenize_and_count, cleanup, documentize_texts, wait
from .const import (
    VECTOR_DB_CONNECTION_STRING,
    DATABASE_HOST,
    DATABASE_USER,
    DATABASE_PASSWORD,
    DATABASE_NAME_EMBEDDINGS,
    DATABASE_PORT,
)
from .sql import DELETE_EMBEDDINGS_QUERY, DELETE_PROJECT_EMBEDDINGS_QUERY


def delete_embeddings(source_instance: Union[DataSource, Project]):
    """Deletes embeddings for a given DataSource or Project."""
    try:
        if isinstance(source_instance, Project):
            organization_id = source_instance.organization.id
            delete_query = DELETE_PROJECT_EMBEDDINGS_QUERY.format(collection_name=organization_id, project_id=source_instance.id)
        else:
            project_id = source_instance.project.id
            organization_id = source_instance.project.organization.id
            delete_query = DELETE_EMBEDDINGS_QUERY.format(collection_name=source_instance.project.id, project_id=project_id, data_id=source_instance.pk)

        with psycopg2.connect(host=DATABASE_HOST, user=DATABASE_USER, password=DATABASE_PASSWORD, database=DATABASE_NAME_EMBEDDINGS, port=DATABASE_PORT) as conn, conn.cursor() as cur:
            cur.execute(delete_query)
            conn.commit()
            print(f'Embeddings deleted successfully: {source_instance}')

    except Exception as e:
        print('Error in delete_embeddings', e)


def vectorize(embedding, texts, project_id):
    wait(seconds=3)
    try:
        vector_store = PGVector.from_documents(
            embedding=embedding,
            documents=texts,
            collection_name=str(project_id),
            connection_string=VECTOR_DB_CONNECTION_STRING,
        )
        vector_store.__del__()
        del vector_store
    except RateLimitError as err:
        msg = getattr(err, "user_message", None) or str(err)
        if "insufficient_quota" in msg or "exceeded your current quota" in msg:
            raise err
    except OpenAIError as err:
        raise err
    except Exception as err:
        raise err


@shared_task(queue=QueueType.EMBEDDINGS.value, max_retries=1, acks_late=True)
def create_text_to_embeddings(data_source_id: int):
    """
    This process runs when the ORM saves the data into the DataChunkProcess table. Please see signal module in projects.
    """
    try:
        data_source_instance = DataSource.objects.get(pk=data_source_id)
    except DataSource.DoesNotExist:
        print('DataSource does not exists.')
        return
    chunk_instances = DataChunkProcess.objects.filter(data_source=data_source_instance)
    if data_source_instance.type == DataSource.WebURL:
        if DataChunkProcess.objects.filter(data_source=data_source_instance, status=DataChunkProcess.ERROR).count() == chunk_instances.count():
            data_source_instance.crawled_status = DataSource.ERROR
            data_source_instance.save()
            return

    if data_source_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
        chunk_instances = chunk_instances.order_by('chunk_index')
    elif data_source_instance.type == DataSource.WebURL:
        # deleting all skipped instances
        skipped_instances_to_be_deleted = chunk_instances.filter(status=DataChunkProcess.SKIPPED)
        skipped_instances_to_be_deleted.delete()
        chunk_instances = chunk_instances.filter(status=DataChunkProcess.READY)
    elif data_source_instance.type == DataSource.SiteMap:
        # deleting all skipped instances
        skipped_instances_to_be_deleted = chunk_instances.filter(status=DataChunkProcess.SKIPPED)
        skipped_instances_to_be_deleted.delete()
        chunk_instances = chunk_instances.filter(status=DataChunkProcess.READY)
    elif data_source_instance.type == DataSource.OneDrive:
        chunk_instances = chunk_instances.filter(status=DataChunkProcess.READY)
    elif data_source_instance.type == DataSource.GoogleDrive:
        chunk_instances = chunk_instances.filter(status=DataChunkProcess.READY)

    error = ''
    crawl_status = False
    try:
        total_tokens = 0
        project_setting_inst = ProjectSetting.objects.get(project=data_source_instance.project)
        embedding = embedding_object(project_setting_inst.combined_model_id)
        len_of_texts = 0
        for chunk_instance in chunk_instances:
            try:
                DataSource.objects.get(pk=data_source_id)
            except Exception as e:
                raise

            texts = documentize_texts(chunk_instance.result_data)
            total_tokens += tokenize_and_count([doc.page_content for doc in texts])
            len_of_texts += len(texts)
            try:
                vectorize(embedding=embedding, texts=texts, project_id=data_source_instance.project.id)
                chunk_instance.status = DataChunkProcess.OK
                chunk_instance.save()
            except Exception as err:
                chunk_instance.status = DataChunkProcess.ERROR
                chunk_instance.error = str(err)
                chunk_instance.save()
                raise err

        words_used = total_tokens * (4 / 3)
        crawl_status = True

        bill_instance = Profile.objects.get(user=data_source_instance.project.user)
        bill_instance.no_of_content = int(bill_instance.no_of_content) + int(words_used)
        bill_instance.save()

        data_source_instance.crawled_status = DataSource.OK if crawl_status else DataSource.ERROR
        data_source_instance.updated_at = datetime.now()
        data_source_instance.crawl_end_time = datetime.now()
        data_source_instance.save()

    except Exception as e:
        data_source_instance.crawled_status = DataSource.ERROR
        data_source_instance.error_message = str(e)
        data_source_instance.save()
        error = e

    finally:

        cleanup(chunk_instances, data_source_instance)
