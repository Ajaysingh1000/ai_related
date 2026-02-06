import os

from mysql.connector import Error
from accounts.models import Profile
from projects.models import EventLog, Project, DataSource, DatabaseMetadata, ProjectSetting
from projects.const import FILE_TYPES
from progpt_backend.utils import get_response_messages
from progpt_backend.aws import S3
from celery import shared_task
from datetime import datetime

from django.contrib.auth.models import User
from django.conf import settings
from progpt_backend.common_langcain_qa import generate_embeddings
from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.utils import log_event
from projects.const import CrawlingState
from progpt_backend.celery import QueueType

s3_instance = S3()
MESSAGES = get_response_messages()


@shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=3, acks_late=True)
def process_files(
    self,
    file_path,
    user_email,
    profile_id,
    project_id,
    data_source_id,
    crawling_type=CrawlingState.CRAWLING.value,
):
    try:
        data_instance = DataSource.objects.get(pk=data_source_id)
        if data_instance.crawled_status != DataSource.IN_PROGRESS:
            data_instance.crawled_status = DataSource.IN_PROGRESS
            data_instance.save()
            request_user = User.objects.get(email=user_email)
            project_instance = Project.objects.get(id=project_id)
            bill_instance = Profile.objects.get(pk=profile_id)

            if crawling_type == CrawlingState.RECRAWLING.value:
                delete_embeddings(data_instance)

            s3_file = s3_instance.get_obj_from_s3(data_instance.data_url, 'projects')
            output_path = os.path.join(settings.MEDIA_ROOT, str(project_instance.id))
            os.makedirs(output_path, exist_ok=True)
            with open(file_path, 'wb') as destination:
                for chunk in iter(lambda: s3_file['Body'].read(1024), b''):
                    destination.write(chunk)
            try:
                file_crawl_status, file_index_status, words_used = generate_embeddings(
                    file_path=file_path,
                    persist_directory=str(project_instance.id),
                    data_source=data_instance,
                    project=project_instance,
                )
                bill_instance.no_of_content = int(bill_instance.no_of_content) + int(words_used)
                bill_instance.save()
                project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
                project_setting_instance.content_count += int(words_used)
                project_setting_instance.save()
                data_instance.crawled_status = DataSource.OK if file_crawl_status else DataSource.ERROR
                data_instance.updated_at = datetime.now()
                data_instance.save()

            except Exception as e:
                print('Exception occured at projects.llm.process_files.try:', e)
                data_instance.crawled_status = DataSource.ERROR
                data_instance.save()

            if os.path.exists(file_path):
                os.remove(file_path)
                print(f'{file_path} has been removed.')
            else:
                print(f'{file_path} does not exist.')
        else:
            print('File is either being crawled or ')
    except DataSource.DoesNotExist:
        print('DataSource does not exist. Hence passing.')
    except Exception as error:
        print('Error in projects.llm.process_files', error)
        if self.request.retries < self.max_retries:
            self.retry(exc=error, countdown=10)
        else:
            data_instance.crawled_status = DataSource.ERROR
            data_instance.save()


def fetch_and_save_metadata(db_instance, conn):
    try:
        if db_instance.db_type.lower() == 'mysql':
            # MySQL connection
            # conn = mysql.connector.connect(
            #     host=db_instance.db_host,
            #     user=db_instance.db_username,
            #     password=db_instance.db_password,
            #     database=db_instance.name,
            #     port=db_instance.db_port,
            # )

            cursor = conn.cursor()

            # Fetch tables
            cursor.execute('SHOW TABLES;')
            tables = cursor.fetchall()

            metadata = {}

            for table in tables:
                table_name = table[0]
                cursor.execute(f'DESCRIBE {table_name};')
                columns = cursor.fetchall()
                metadata[table_name] = [column[0] for column in columns]

            cursor.close()
            conn.close()

        elif db_instance.db_type.lower() == 'postgres':
            # conn = psycopg2.connect(CONNECTION_STRING)
            # PostgreSQL connection
            # conn = psycopg2.connect(
            #     dbname=db_instance.name,
            #     user=db_instance.db_username,
            #     password=db_instance.db_password,
            #     host=db_instance.db_host,
            #     port=db_instance.db_port,
            # )
            cursor = conn.cursor()

            # Fetch tables from the 'public' schema
            cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';")
            tables = cursor.fetchall()

            metadata = {}

            for table in tables:
                table_name = table[0]
                cursor.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name = '{table_name}';")
                columns = cursor.fetchall()
                metadata[table_name] = [column[0] for column in columns]

            cursor.close()
            conn.close()

        else:
            raise ValueError(f'Unsupported database type: {db_instance.db_type}')

        # Save metadata
        project_id = db_instance.project.id
        db_metadata_instance = DatabaseMetadata(project_id=project_id, metadata=metadata)
        db_metadata_instance.save()
        print(f'Metadata for project {project_id} saved successfully.')

    except Error as e:
        print(f'Error fetching and saving metadata: {e}')
    except Exception as e:
        print(f'Unexpected error: {e}')
