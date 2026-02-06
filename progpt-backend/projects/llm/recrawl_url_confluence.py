import os
from progpt_backend.common_langcain_qa import generate_embeddings
from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.utils import log_event
from projects.models import DataSource, Project, ProjectSetting, EventLog
from accounts.models import Profile
from datetime import datetime
from celery import shared_task
from django.contrib.auth.models import User
from progpt_backend.celery import QueueType
from progpt_backend.exceptions import PlanContentLimitExceededException


@shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=3, acks_late=True)
def recrawl_url_confluence(self, input, user, data_source_id, project_id, profile_id):
    request_user = User.objects.get(email=user)
    project_instance = Project.objects.get(id=project_id)
    file_crawl_status = False
    data_instance = None
    try:
        data_instance = DataSource.objects.get(pk=data_source_id)
        bill_instance = Profile.objects.get(pk=profile_id)
        plan_details = bill_instance.subscription

        if int(plan_details.allowed_no_of_content) <= int(bill_instance.no_of_content):
            raise PlanContentLimitExceededException("You have reached the word limit of your plan. Upgrade to add more resources.")
        delete_embeddings(data_instance)
        if data_instance.type == DataSource.WebURL:
            file_crawl_status, file_index_status, words_used = generate_embeddings(
                urls=input,
                persist_directory=str(data_instance.project),
                data_source=data_instance,
                project=project_instance,
            )
        elif data_instance.type == DataSource.Confluence:

            file_crawl_status, file_index_status, words_used = generate_embeddings(
                config=input,
                persist_directory=str(data_instance.project),
                project=project_instance,
                data_source=data_instance,
            )
        else:
            print('Type of document doest exist')
        bill_instance.no_of_content = int(bill_instance.no_of_content) + int(words_used)
        bill_instance.save()
        project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
        project_setting_instance.content_count += int(words_used)
        project_setting_instance.save()
        data_instance.crawled_status = DataSource.OK if file_crawl_status else DataSource.ERROR
        data_instance.updated_at = datetime.now()
        data_instance.save()

    except DataSource.DoesNotExist:
        print('Data source does not exist')
    except PlanContentLimitExceededException as error:
        print(f'Error::\n projects.llm.recrawl_url_confluence: {str(error)}')
        data_instance.crawled_status = 'error'
        data_instance.save()
    except Exception as error:
        if self.request.retries == 3:
            data_instance.crawled_status = 'error'
            data_instance.save()
        self.retry(exc=error, countdown=10)
