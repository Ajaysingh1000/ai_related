import logging
import base64
from projects.models import DataSource, EventLog, BucketData
from accounts.models import Profile
from django.db.models import Q
from datetime import datetime, timedelta
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from projects.llm import recrawl_url_confluence
from django.utils import timezone
from progpt_backend.utils import confluence_dataChunk_creation, log_event
from projects.utils.s3_data_loader import extract_and_load_from_s3
from progpt_backend.utils import decrypt_data

logger = logging.getLogger(__name__)


def auto_recrawl_cron_job():
    try:

        today = timezone.now()
        filters = Q()

        # Define time deltas
        time_deltas = {
            "1_days": timedelta(days=1),
            "7_days": timedelta(days=7),
            "every_month": timedelta(days=30),
            "every_quarter": timedelta(days=90),
            "every_year": timedelta(days=365),
        }

        buffer_time = timedelta(minutes=15)
        bill_instance = None
        # Construct a dynamic query
        for auto_crawl_time, delta in time_deltas.items():
            filters |= Q(auto_crawl_time=auto_crawl_time, crawl_end_time__lte=(today - delta + buffer_time))

        # Fetch all required data sources in one query
        all_data_sources = DataSource.objects.filter(filters, Q(type__in=[DataSource.Confluence, DataSource.WebURL, DataSource.SiteMap, DataSource.AWS_S3]))

        for data_source in all_data_sources:

            if data_source.project.user:
                try:
                    if not data_source.project.is_sa_agent:
                        bill_instance = Profile.objects.get(user=data_source.project.user)

                    if data_source.type in (DataSource.WebURL, DataSource.SiteMap):
                        data_source.crawled_status = DataSource.PENDING
                        data_source.save()
                        log_event(project=data_source.project, event_type=EventLog.RECRAWLED, user=data_source.project.user, data_source=data_source, message=f"Auto recrawl initiated for {data_source.type} - {data_source.name}")
                        # q1_process.delay(data_source_id=data_source.pk, billing_instance_id=bill_instance.pk)
                        trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_source.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

                    elif data_source.type == DataSource.Confluence:
                        space_key = [
                            data_source.name,
                            str(data_source.is_fetch_attachments_enabled),
                        ]
                        api_key = base64.b64decode(data_source.confluence_api_key).decode('utf-8')
                        config = {
                            'confluence_url': data_source.data_url,
                            'username': data_source.confluence_username,
                            'api_key': api_key,
                            'space_key': [space_key],
                        }
                        data_source.crawled_status = DataSource.PENDING
                        data_source.save()

                        user_email = data_source.project.user.email if hasattr(data_source.project.user, 'email') else ""
                        chunk = confluence_dataChunk_creation(
                            data_src=data_source,
                            configuration=config,
                            is_recrawling=True,
                        )
                        log_event(project=data_source.project, event_type=EventLog.RECRAWLED, user=data_source.project.user, message=f"Auto recrawl initiated for Confluence - {data_source.name}")
                        trigger_lambda(
                            event_type=LambdaEvent.Q2,
                            data_source_id=data_source.pk,
                            chunk_id=chunk.pk,
                            billing_instance_id=bill_instance.pk if bill_instance else None,
                        )
                        # recrawl_url_confluence.delay(
                        #     input=config,
                        #     user=user_email,
                        #     data_source_id=data_source.pk,
                        #     project_id=data_source.project.id,
                        #     profile_id=bill_instance.pk,
                        # )

                    # elif data_source.type == DataSource.AWS_S3:
                    #     data_source.crawled_status = DataSource.PENDING
                    #     data_source.save()
                    #     log_event(project=data_source.project, event_type=EventLog.RECRAWLED, user=data_source.project.user, message=f"Auto recrawl initiated for AWS S3 - {data_source.name}")
                    #     # q1_process.delay(data_source_id=data_source.pk, billing_instance_id=bill_instance.pk)
                    #     trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_source.pk, billing_instance_id=bill_instance.pk)

                except Profile.DoesNotExist:
                    pass
    except Exception as e:
        pass


# from projects.utils.s3_data_loader import update_s3_data_sources


def auto_crawl_for_s3():
    today = timezone.now()
    bill_instance = None

    # Define crawl schedules
    time_deltas = {
        "1_days": timedelta(days=1),
        "7_days": timedelta(days=7),
        "every_month": timedelta(days=30),
        "every_quarter": timedelta(days=90),
        "every_year": timedelta(days=365),
    }
    buffer_time = timedelta(minutes=15)

    # Build filter for scheduled DataSources
    filters = Q()
    for auto_crawl_time, delta in time_deltas.items():
        filters |= Q(auto_crawl_time=auto_crawl_time, crawl_end_time__lte=(today - delta + buffer_time))

    # Process each S3 bucket
    bucket_all_data = BucketData.objects.all()
    for bucket_data in bucket_all_data:

        # Get all scheduled DataSources due for crawl
        due_sources = bucket_data.bucket_data_sources.exclude(auto_crawl_time="never")
        if not due_sources.exists():
            continue

        # Collect all existing S3 keys for this bucket
        existing_keys = list(bucket_data.bucket_data_sources.values_list("name", flat=True))

        if not bucket_data.project.is_sa_agent:
            bill_instance = Profile.objects.get(id=bucket_data.project.organization.owner)

        # Prepare AWS config
        aws_config = {
            "aws_access_key_id": decrypt_data(bucket_data.aws_access_key_id),
            "aws_secret_access_key": decrypt_data(bucket_data.aws_secret_access_key),
            "region_name": bucket_data.aws_region,
            "bucket_name": bucket_data.bucket_name,
            "prefix_list": bucket_data.prefix_list,
        }

        # Handle existing DataSources
        for ds in due_sources:
            if ds.is_update_auto_crawl:
                # Skip re-crawl for existing
                continue
            else:
                # Re-crawl existing
                ds.crawled_status = DataSource.PENDING
                ds.times_crawled += 1
                ds.save(update_fields=["crawled_status", "updated_at", "times_crawled"])
                trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=ds.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

        # Always check for new files in S3 (even if due_sources is empty)
        extract_and_load_from_s3(aws_keys_list=[aws_config], project_instance=bucket_data.project, request_user=bucket_data.user, bill_instance=bill_instance, aws_url_list_names=existing_keys, is_update_auto_crawl=False)  # always False for new files
