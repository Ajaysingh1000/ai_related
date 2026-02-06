import os
import json
import boto3
import django
import traceback
import asyncio
from asgiref.sync import sync_to_async


# Set Django settings
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")
django.setup()

from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsDatachunkprocess as DataChunkProcess,
    AccountsFeatureaccess as FeatureAccess
)
from processor import ConfluenceProcessor
from handlers import file_handler, web_urls_handler
from utils import send_crawl_status_to_channel_layer

AWS_REGION = os.environ.get("AWS_REGION_LAMBDA", "ap-south-1")
sqs_client = boto3.client("sqs", region_name=AWS_REGION)

Q2_CRAWLER_SQS = os.environ.get("Q2_CRAWLER_SQS")
Q3_EMBEDDING_SQS = os.environ.get("Q3_EMBEDDING_SQS")
TIMEOUT_BUFFER = int(os.environ.get("TIMEOUT_BUFFER", 30000))  # 30-second buffer
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", 3))
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", 5))

def lambda_handler(event, context):
    print("🚀 Lambda crawler handler started")
    batch_item_failures = []
    all_records = event.get("Records", [])

    for i, record in enumerate(all_records):
        message_id = record.get("messageId")
        receipt_handle = record['receiptHandle']
        data_source_instance = None
        try:
            message_body = json.loads(record.get("body", "{}"))
            attempt = record.get("attributes", {}).get("ApproximateReceiveCount", "1")
            print(f"📨 Message ID: {message_id} | Attempt: {attempt} | Message body: {message_body}")

            if not message_body:
                print("⚠️ Empty message body — skipping.")
                continue

            data_source_id = message_body.get("data_source_id")
            chunk_id = message_body.get("chunk_id", None)
            start_from = message_body.get("start_from")

            try:
                data_source_instance = DataSource.objects.select_related('project__organization').get(id=data_source_id)
                billing_instance = FeatureAccess.objects.get(profile_user=data_source_instance.project.organization.owner)
            except (DataSource.DoesNotExist, FeatureAccess.DoesNotExist) as db_e:
                print(f"❌ Cannot find DataSource or FeatureAccess for id {data_source_id}. Skipping. Error: {db_e}")
                if data_source_instance and isinstance(db_e, FeatureAccess.DoesNotExist):
                    data_source_instance.status = DataSource.ERROR
                    data_source_instance.error_message = json.dumps({"error": "FeatureAccess not found"})
                    data_source_instance.save(update_fields=["status", "error_message"])
                    send_crawl_status_to_channel_layer(ds_id=data_source_instance.id, project_id=data_source_instance.project.id)
                continue
            
            if data_source_instance.type == DataSource.WebURL or data_source_instance.type == DataSource.SiteMap:
                result = asyncio.run(
                    process_task_web_url(
                        data_source_instance, 
                        start_from, context, 
                        billing_instance=billing_instance, 
                        chunk_id=chunk_id
                        )
                )
            elif data_source_instance.type == DataSource.Confluence:
                result = process_task_confluence(data_source_instance, chunk_id, context, billing_instance=billing_instance)
            else:
                result = process_task(data_source_instance, start_from, context, billing_instance=billing_instance, chunk_id=chunk_id)

            # If the task self-terminates due to a pending timeout, it has already
            # re-queued itself. We should stop processing more items in this batch.
            if result == "TIME_OUT":
                print("🚦 Halting processing due to imminent timeout.")
                remaining_records = all_records[i + 1:]
                
                if remaining_records:
                    print(f"⏰ Re-queuing {len(remaining_records)} unprocessed messages as NEW messages.")
                    
                    entries_to_resend = [
                        {
                            'Id': rec['messageId'], # A unique ID for this entry in the batch request
                            'MessageBody': rec['body'] # The original message body
                        }
                        for rec in remaining_records
                    ]
                    
                    try:
                        # Use send_message_batch to create new, clean copies
                        response = sqs_client.send_message_batch(
                            QueueUrl=Q2_CRAWLER_SQS,
                            Entries=entries_to_resend
                        )
                        print("✅ Successfully re-queued unprocessed messages.")
                        if response.get('Failed'):
                            print(f"🚨 Some messages failed to be re-queued: {response['Failed']}")

                    except Exception as batch_e:
                        print(f"🚨 CRITICAL: Could not re-queue messages with send_message_batch. Error: {batch_e}")
                
                # IMPORTANT: Break the loop. The original messages (including unprocessed ones)
                # will be deleted from the queue because this Lambda invocation will succeed.
                break

        except Exception as e:
            is_final_attempt = int(attempt) >= MAX_RETRIES

            if is_final_attempt:
                print(f"🚨 FINAL ATTEMPT FAILED for message ID: {message_id}. Marking as permanent error in DB.")
                # --- BUG FIX #3: Prevent UnboundLocalError ---
                if data_source_instance:
                    data_source_instance.crawled_status = DataSource.ERROR
                    data_source_instance.error_message = json.dumps({"error": str(e), "error-details": traceback.format_exc()})
                    data_source_instance.save(update_fields=["crawled_status", "error_message"])
                    send_crawl_status_to_channel_layer(ds_id=data_source_id, project_id=data_source_instance.project.id)
                
            
            else:
                # It's not the final attempt, so return it for a proper SQS retry.
                print(f"💥 Error on attempt {attempt}. Will be retried by SQS.")
            batch_item_failures.append({"itemIdentifier": message_id})

            traceback.print_exc()

    print(f"✅ Lambda completed | Failed messages: {len(batch_item_failures)}")
    return {"batchItemFailures": batch_item_failures}

def change_message_visibility(receipt_handle=None, queue_url=Q2_CRAWLER_SQS, visibility_timeout=None):
    try:
        if visibility_timeout is None:
            visibility_timeout = int(os.environ.get("VISIBILITY_TIMEOUT", 60))

        sqs_client.change_message_visibility(
            QueueUrl=queue_url,
            ReceiptHandle=receipt_handle,
            VisibilityTimeout=visibility_timeout
        )
        print(f"🔄 Visibility changed to {visibility_timeout} sxssage.")
    except Exception as e:
        print(f"🚨 Error changing visibility: {str(e)}")

def process_task(data_source_instance, start_from, context, **kwargs):
    data_source_type = data_source_instance.type
    chunk_id = kwargs.get("chunk_id")
    print(f"DS {data_source_instance.id} | {data_source_type} | Chunk ID: {chunk_id}")

    if chunk_id:
        all_data_chunks = DataChunkProcess.objects.filter(id=chunk_id)
    else:
        all_data_chunks = DataChunkProcess.objects.filter(data_source=data_source_instance).order_by("id")

    all_data_chunks = all_data_chunks.exclude(status__in=[
        DataChunkProcess.OK, DataChunkProcess.IN_PROGRESS, DataChunkProcess.READY, DataChunkProcess.SKIPPED
    ])

    if start_from:
        all_data_chunks = all_data_chunks.filter(id__gte=start_from)

    for chunk_instance in all_data_chunks[:BATCH_SIZE]:
        chunk_instance.refresh_from_db()

        if chunk_instance.status in {DataChunkProcess.OK, DataChunkProcess.IN_PROGRESS, DataChunkProcess.READY, DataChunkProcess.SKIPPED}:
            print(f"⏭️ Skipped chunk {chunk_instance.id} — already processed/in progress.")
            continue

        if context.get_remaining_time_in_millis() < TIMEOUT_BUFFER:
            print(f"⏰ Timeout close! Re-queuing from chunk {chunk_instance.id}")
            sqs_client.send_message(
                QueueUrl=Q2_CRAWLER_SQS,
                MessageBody=json.dumps({
                    "data_source_id": data_source_instance.id,
                    # "chunk_id": chunk_instance.id,
                    "start_from": chunk_instance.id
                })
            )
            return "TIME_OUT"

        crawler_data_chunk(data_source_type, chunk_instance, context)

    pending_chunks_count = DataChunkProcess.objects.filter(
        data_source=data_source_instance,
        status__in=[DataChunkProcess.IN_PROGRESS, DataChunkProcess.PENDING]
    ).count()

    if pending_chunks_count > 0:
        print(f"🕒🕒 Waiting on {pending_chunks_count} other chunk(s) to finish for data_source {data_source_instance.id}.")
        return "WAITING_FOR_CHUNKS"
    else:
        try:
            print(f"✅ 🎉 All chunks done for data_source {data_source_instance.id} — sending to embedding queue.")
            sqs_client.send_message(
                QueueUrl=Q3_EMBEDDING_SQS,
                MessageBody=json.dumps({"data_source_id": data_source_instance.id})
            )
            return "SEND_TO_NEXT"
        except Exception as e:
            print(f"❌ Failed sending to embedding queue for data_source {data_source_instance.id}: {str(e)}")
            traceback.print_exc()
            raise e

def crawler_data_chunk(data_source_type, chunk_instance, context):
    try:
        print(f"DS {data_source_type} | 🚀 Processing chunk {chunk_instance.id} | Name: {chunk_instance.name}")
        chunk_instance.status = DataChunkProcess.IN_PROGRESS
        chunk_instance.save(update_fields=["status"])

        handler = {
            DataSource.WebURL: web_urls_handler.handler,
            DataSource.Uploads: file_handler.handler,
            DataSource.AWS_S3 : file_handler.handler,
            DataSource.OneDrive: file_handler.handler,
            DataSource.GoogleDrive: file_handler.handler,
            # DataSource.SiteMap: sitemap_crawler.lambda_handler,
        }.get(data_source_type)

        if handler:
            handler(chunk_instance, context)
        else:
            raise ValueError(f"⚠️ No handler for data source type {data_source_type}")

    except Exception as e:
        chunk_instance.status = DataChunkProcess.ERROR
        chunk_instance.save(update_fields=["status"])
        print(f"💥 Chunk {chunk_instance.id} processing failed: {str(e)}")
        traceback.print_exc()
        raise

async def process_task_web_url(data_source_instance, start_from, context, **kwargs):
    """
    """
    data_source_type = data_source_instance.type
    chunk_id = kwargs.get("chunk_id")
    print(f"🚀 Initializing and running WebUrlProcessor for DataSource ID: {data_source_instance.id}")
    if not (data_source_instance.type == DataSource.WebURL or data_source_instance.type == DataSource.SiteMap): 
        raise ValueError("⚠️ Invalid data source type for WebUrlProcessor.")
    processor = web_urls_handler.WebUrlProcessor(data_source_instance)
    result = await processor.run(context)
    print(f"✅ Finished web URL handler for DataSource ID: {data_source_instance.id}")

        
    if result == "TIME_OUT":
        print(f"⏰ Timeout close! Re-queuing from chunk {chunk_id}")
        sqs_client.send_message(
            QueueUrl=Q2_CRAWLER_SQS,
            MessageBody=json.dumps({
                "data_source_id": data_source_instance.id,
                "start_from": chunk_id
            })
        )
        print(f"🚦 Re-queued data_source {data_source_instance.id} due to timeout.")
        return "TIME_OUT"
    pending_chunks_count = await sync_to_async(
        lambda: DataChunkProcess.objects.filter(
            data_source=data_source_instance,
            status__in=[DataChunkProcess.IN_PROGRESS, DataChunkProcess.PENDING]
        ).count()
    )()
    if pending_chunks_count > 0:
        print(f"🕒🕒 Waiting on {pending_chunks_count} other chunk(s) to finish for data_source {data_source_instance.id}.")
        return "WAITING_FOR_CHUNKS"
    
    else:
        try:
            print(f"✅ 🎉 All chunks done for data_source {data_source_instance.id} — sending to embedding queue.")
            ready_chunks_count = await sync_to_async(
                lambda: DataChunkProcess.objects.filter(
                    data_source=data_source_instance,
                    status=DataChunkProcess.READY
                ).count()
            )()
            if ready_chunks_count == 0: 
                print(f"⚠️ No chunks ready for data_source {data_source_instance.id}.")
                data_source_instance.crawled_status = DataSource.ERROR
                data_source_instance.error_message = json.dumps({"error": "No ready chunks found"})
                await sync_to_async(data_source_instance.save)(update_fields=["crawled_status", "error_message"])
                send_crawl_status_to_channel_layer(ds_id=data_source_instance.id, project_id=data_source_instance.project.id)
                print(f"❌ DataSource {data_source_instance.id} marked as ERROR due to no ready chunks.")
                return "NO_READY_CHUNKS"
            sqs_client.send_message(
                QueueUrl=Q3_EMBEDDING_SQS,
                MessageBody=json.dumps({"data_source_id": data_source_instance.id})
            )
            return "SEND_TO_NEXT"
        except Exception as e:
            print(f"❌ Failed sending to embedding queue for data_source {data_source_instance.id}: {str(e)}")
            traceback.print_exc()
            raise e



def process_task_confluence(data_source_instance, chunk_id, context, **kwargs):
    try:
        chunk_instance = DataChunkProcess.objects.get(pk=chunk_id)

        processor = ConfluenceProcessor(chunk_instance)
        documents = processor.process()

        if documents is None:
            raise ValueError("⚠️ Processor returned None instead of a list of documents.")
        if not hasattr(documents, '__iter__'):
            raise TypeError("⚠️ Processor returned a non-iterable object.")

        parsed_text = []
        for doc in documents:
            if not hasattr(doc, 'metadata') or not hasattr(doc, 'page_content'):
                raise AttributeError("⚠️ Document missing 'metadata' or 'page_content' attribute.")
            parsed_text.append({
                "metadata": doc.metadata,
                "page_content": doc.page_content
            })

        chunk_instance.result_data = json.dumps(parsed_text)
        chunk_instance.status = DataChunkProcess.READY
        chunk_instance.save(update_fields=["result_data", "status"])

        pending_chunks_count = DataChunkProcess.objects.filter(
            data_source=data_source_instance,
            status__in=[DataChunkProcess.IN_PROGRESS, DataChunkProcess.PENDING]
        ).count()
        if pending_chunks_count > 0:
            print(f"🕒🕒 Waiting on {pending_chunks_count} other chunk(s) to finish for data_source {data_source_instance.id}.")
            return "WAITING_FOR_CHUNKS"
        else:
            try:
                print(f"✅ 🎉 All chunks done for data_source {data_source_instance.id} — sending to embedding queue.")
                sqs_client.send_message(
                    QueueUrl=Q3_EMBEDDING_SQS,
                    MessageBody=json.dumps({"data_source_id": data_source_instance.id})
                )
                return "SEND_TO_NEXT"
            except Exception as e:
                print(f"❌ Failed sending to embedding queue for data_source {data_source_instance.id}: {str(e)}")
                traceback.print_exc()
                raise e
    except Exception as e:
        print(f"❌ Error in process_task_confluence: {str(e)}")
        traceback.print_exc()
        raise


if __name__ == "__main__":
    test_event = {
        "Records": [
            {
                "receiptHandle": "testing",
                "messageId": "1",
                "body": json.dumps({
                    "data_source_id": 	626,
                    # "chunk_id": 3169,
                    "start_from": None
                })
            }
        ]
    }

    class MockContext:
        def get_remaining_time_in_millis(self):
            return TIMEOUT_BUFFER + 1000000

    context = MockContext()
    lambda_handler(test_event, context=context)
