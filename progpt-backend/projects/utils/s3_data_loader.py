from datetime import datetime
import traceback

from rest_framework.response import Response
from rest_framework import status
from projects.models import DataSource, EventLog, BucketData
from progpt_backend.aws import S3
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from django.conf import settings
from projects.const import MAX_FILE_SIZE, FILE_EXTENSIONS_SUPPORTED
from progpt_backend.utils import encrypt_data, decrypt_data, log_event


def extract_and_load_from_s3(aws_keys_list, project_instance, request_user, bill_instance, aws_url_list_names=None, is_update_auto_crawl=False):
    """
    Extracts AWS config from aws_keys_list and loads files from S3 into DataSource.

    Args:
        aws_keys_list (list): List containing AWS credentials/config.
        project_instance (Project): Django project instance.
        request_user (User): Django user instance.
        aws_url_list_names (list or None): List of S3 keys to skip (already processed).
    """
    if not aws_keys_list:
        raise ValueError("aws_keys_list is empty")

    aws_config = aws_keys_list[0]
    access_key = encrypt_data(aws_config.get("aws_access_key_id", ""))
    secret_key = encrypt_data(aws_config.get("aws_secret_access_key", ""))
    region_name = aws_config.get("region_name", "")
    bucket = aws_config.get("bucket_name", "")
    base_prefix_list = aws_config.get("prefix_list", [])

    try:
        s3_aws_instance = S3(bucket, decrypt_data(access_key), decrypt_data(secret_key), region_name)
        existing_keys_set = set(aws_url_list_names) if aws_url_list_names else set()
        added = 0
        skipped = 0

        # Create or get bucket data entry
        bucket_data, created = BucketData.objects.get_or_create(project=project_instance, bucket_name=bucket, aws_region=region_name, defaults={'aws_access_key_id': access_key, 'aws_secret_access_key': secret_key, 'prefix_list': base_prefix_list, 'user': request_user, 'is_active': True})

        # Update bucket data if it already existed
        if not created:
            bucket_data.aws_access_key_id = access_key
            bucket_data.aws_secret_access_key = secret_key
            bucket_data.prefix_list = base_prefix_list
            bucket_data.updated_at = datetime.now()
            bucket_data.save()

        if not base_prefix_list:
            base_prefix_list.append({'prefix': ''})

        bucket_data.bucket_data_sources.all().update(is_update_auto_crawl=is_update_auto_crawl)

        for data in base_prefix_list:
            prefix = data.get("prefix", '')
            url_crawl = data.get("url_crawl", "never")
            files = s3_aws_instance.list_all_files_recursive(bucket=bucket, prefix=prefix)
            files = [f for f in files if not f.endswith("/") and f.split('.')[-1].lower() in FILE_EXTENSIONS_SUPPORTED]
            print(f"Found {len(files)} files in S3 prefix : {prefix}")

            for file_key in files:
                if file_key.split("/")[-1] in existing_keys_set:
                    if added == len(files):
                        skipped += 1
                    continue

                file_metadata = s3_aws_instance.s3_client.head_object(Bucket=bucket, Key=file_key)
                if file_metadata['ContentLength'] > MAX_FILE_SIZE:
                    continue

                data_instance = DataSource(
                    project=project_instance,
                    name=file_key.split("/")[-1],
                    data_url=file_key,
                    crawled_status=DataSource.PENDING,
                    type=DataSource.AWS_S3,
                    updated_at=datetime.now(),
                    created_at=datetime.now(),
                    user=request_user,
                    auto_crawl_time=url_crawl,
                    is_update_auto_crawl=is_update_auto_crawl,
                    bucket_data=bucket_data,  # Associate with bucket data
                )
                added += 1
                data_instance.save()
                log_event(project=project_instance, event_type=EventLog.ADDED, user=request_user, message="Files has been added successfully.", data_source=data_instance)
                # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                if added > 10:
                    return {"status": "Success", "message": "Only 10 files will add at a time."}

        if added == 0:
            return {"status": "skipped", "message": "All files were already processed or skipped due to size."}
        return {"status": "success", "message": f"{added} files added successfully.", "added": added, "skipped": {skipped}}
    except Exception as e:
        traceback.print_exc()
        print(e)
        response_data = {'error': str(e)}
        raise RuntimeError("Error loading files from S3: The AWS Access Key or Secret Key Id you provided does not exist.")
