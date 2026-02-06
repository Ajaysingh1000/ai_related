import sys
import os
import django
import boto3
import json

# Set Django settings
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")

# Setup Django before importing models
django.setup()
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import logging

from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsDatachunkprocess as DataChunkProcess,
    AccountsProfile as Profile,
    AccountsPlansandfeature as Plansandfeature,
    AccountsFeatureaccess as FeatureAccess,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", 10))
Q2_CRAWLER_SQS = os.environ.get("Q2_CRAWLER_SQS")
AWS_REGION = os.environ.get("AWS_REGION_LAMBDA", "ap-south-1")
sqs_client = boto3.client("sqs", region_name=AWS_REGION)


def send_chunk_to_sqs(chunk: DataChunkProcess):
    try:
        sqs_client.send_message(QueueUrl=Q2_CRAWLER_SQS, MessageBody=json.dumps({"data_source_id": chunk.data_source.pk, "chunk_id": chunk.id, "chunk_name": chunk.name}))
        print(f"📤 Sent chunk {chunk.id} to SQS")
    except Exception as e:
        print(f"❌ Exception during SQS send: {str(e)}")


def lambda_handler(data_instance, **kwargs):
    try:
        print(f"🚀 Starting preprocessing for data source ID {data_instance.id}")

        chunk_qs = DataChunkProcess.objects.filter(data_source=data_instance)
        if chunk_qs.exists():
            print("✅ Chunk processes already exist. Skipping creation.")
            return {"success": True, "chunks_created": 0}

        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/xml, text/xml, */*;q=0.9"}

        response = requests.get(data_instance.data_url, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "lxml-xml")

        feature_access = FeatureAccess.objects.select_related('plan_name').get(profile_user__user=data_instance.user)
        allowed_suburls = feature_access.allowed_no_of_suburls

        chunk_instances = []
        unique_urls = set()
        for count, loc in enumerate(soup.find_all("loc"), start=1):
            # if count > allowed_suburls:
            #     break
            if not loc.text or loc.text in unique_urls:
                continue
            unique_urls.add(loc.text)

            chunk_instances.append(
                DataChunkProcess(
                    data_source=data_instance,
                    data_url=loc.text,
                    name=loc.text,
                    status=DataChunkProcess.PENDING,
                )
            )
        print("OK")
        created_chunks = DataChunkProcess.objects.bulk_create(chunk_instances)
        print(f"✅ Created {len(created_chunks)} chunk processes")

        # Send first chunk with data source id
        if created_chunks:
            first_chunk = created_chunks[0]
            send_chunk_to_sqs(first_chunk)

        print(f"📤 Enqueued first chunk with data source id {data_instance.id} to SQS")
        return {"success": True, "chunks_created": len(created_chunks)}

    except Exception as e:
        print(f"❌ Error in sitemap preprocessing for data_source ID {getattr(data_instance, 'id', 'unknown')}")
        return {"success": False, "error": str(e)}


def delete_all_chunk_processes(data_source_instance):
    process_instances = DataChunkProcess.objects.filter(data_source=data_source_instance)
    process_instances.delete()


if __name__ == "__main__":
    # Simulate the AWS Lambda event
    event = {
        'data_source_id': 4579,
        'context': {
            'sitemap_urls': [],
        },
    }
    lambda_handler(event, context=[])
