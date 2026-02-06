import os
import traceback
import boto3
import json
from progpt_backend.apps.db_models.models import (
    ProjectsDatachunkprocess as DataChunkProcess,
    ProjectsDatasource as DataSource,
)

AWS_REGION = os.environ.get("AWS_REGION_LAMBDA", "ap-south-1")
sqs_client = boto3.client("sqs", region_name=AWS_REGION)
Q2_CRAWLER_SQS = os.environ.get("Q2_CRAWLER_SQS")


class ProcessWebURLHandler:
    def __init__(self, data_src_instance):
        self.data_src_instance = data_src_instance

    def delete_all_chunk_processes(self, data_source_instance):
        process_instances = DataChunkProcess.objects.filter(data_source=data_source_instance)
        process_instances.delete()

    def process_weburl(self, data_instance: DataSource, limit_of_suburls: str = 50):
        print(data_instance.times_crawled)
        if data_instance.times_crawled >= 1:
            self.delete_all_chunk_processes(data_instance)
        first_data_chunk_process, _ = DataChunkProcess.objects.get_or_create(data_source_id=data_instance.pk, data_url=data_instance.data_url, name=data_instance.data_url, defaults={"status": DataChunkProcess.PENDING})
        print("first_data_chunk_process", first_data_chunk_process)
        return first_data_chunk_process
        # q3_process.delay(first_data_chunk_process.pk, limit_of_suburls, data_instance.is_fetch_attachments_enabled) # TO DO - Send this in queue


def handler(data_instance, **kwargs):
    try:
        print("---- web url handler:: started ----")
        web_url_handler = ProcessWebURLHandler(data_src_instance=data_instance)
        chunk = web_url_handler.process_weburl(data_instance=data_instance, limit_of_suburls=50)

        print("---- web url handler:: completed ----")

        # Sending a single message to the SQS queue
        sqs_client.send_message(QueueUrl=Q2_CRAWLER_SQS, MessageBody=json.dumps({"data_source_id": chunk.data_source.pk, "chunk_id": chunk.id, "chunk_name": chunk.name}))

        print(f"✅ Finished web URL send to sqs DataSource ID: {data_instance.id}")

    except Exception as e:
        print(f"Error in WebURLHandler: {str(e)}")
        traceback.print_exc()
        raise e
