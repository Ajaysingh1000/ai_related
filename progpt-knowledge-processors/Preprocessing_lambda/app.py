import os
import json
import boto3
import traceback
import django
from django.utils import timezone
from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")
django.setup()

from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsProject as Project,
    ProjectsDatachunkprocess as DataChunkProcess,
    ChatbotChatconversation as ChatConversation,
    ChatbotChatmessage as ChatMessage,
)
from handlers import file_handler, web_url_handler, sitemap_handler
from utils import delete_embeddings, generate_conversation_summary_title, send_to_channel_layer, send_crawl_status_to_channel_layer

AWS_REGION = os.environ.get("AWS_REGION_LAMBDA", "ap-south-1")
sqs_client = boto3.client("sqs", region_name=AWS_REGION)
Q1_PREPROCESSING_SQS = os.environ.get('Q1_PREPROCESSING_SQS')


def change_message_visibility(receipt_handle=None, queue_url=Q1_PREPROCESSING_SQS, visibility_timeout=None):
    """Change message visibility to make it immediately available"""
    try:
        if visibility_timeout is None:
            visibility_timeout = int(os.environ.get("VISIBILITY_TIMEOUT", 60))

        sqs_client.change_message_visibility(
            QueueUrl=queue_url,
            ReceiptHandle=receipt_handle,
            VisibilityTimeout=visibility_timeout
        )
        print(f"🔄 Message visibility changed to {visibility_timeout} seconds for reprocessing ✅")
    except Exception as e:
        print(f"🚨 Error changing visibility: {str(e)}")


def process_crawler_event(data_src_id):
    """Process a single crawler event"""
    print(f"⚙️ Starting crawler processing for DataSource ID: {data_src_id}")

    try:
        data_src = DataSource.objects.get(id=data_src_id)
    except DataSource.DoesNotExist:
        print(f"❌ DataSource {data_src_id} not found 🤷🏻‍♀️ Skipping...")
        return {"status": "skipped"}

    if data_src.crawled_status in {DataSource.OK, DataSource.IN_PROGRESS}:
        print(f"ℹ️ DataSource {data_src_id} is already processed or in progress 🚀 Skipping...")
        return {"status": "skipped"}

    data_src.crawled_status = DataSource.IN_PROGRESS
    data_src.crawl_start_time = timezone.now()
    data_src.save(update_fields=['crawled_status', 'crawl_start_time'])
    print(f"🕒 DataSource {data_src_id} status set to IN_PROGRESS")
    send_crawl_status_to_channel_layer(ds_id=data_src_id, project_id=data_src.project.id)

    try:
        handlers = {
            DataSource.Uploads: file_handler.handler,
            DataSource.WebURL: web_url_handler.handler,
            DataSource.AWS_S3 : file_handler.handler,
            DataSource.OneDrive: file_handler.handler,
            DataSource.GoogleDrive: file_handler.handler,
            DataSource.SiteMap: sitemap_handler.lambda_handler
        }
        
        handler = handlers.get(data_src.type)
        if not handler:
            raise ValueError(f"No handler found for type {data_src.type} ⚠️")

        handler(data_src)
        print(f"✅ Successfully processed DataSource ID: {data_src_id}")
        return {"status": "success"}

    except Exception as e:
        data_src.crawled_status = DataSource.ERROR
        data_src.save()
        send_crawl_status_to_channel_layer(ds_id=data_src_id, project_id=data_src.project.id)
        print(f"🔥 Processing failed for DataSource {data_src_id}: {str(e)}")
        print(traceback.format_exc())
        raise e
    
def process_recrawler_event(data_src_id):
    print(f"⚙️ Starting recrawler processing for DataSource ID: {data_src_id}")
    
    try:
        data_src = DataSource.objects.get(id=data_src_id)
    except DataSource.DoesNotExist:
        print(f"❌ DataSource {data_src_id} not found 🤷🏻‍♀️ Skipping...")
        return {"status": "skipped"}
    
    if data_src.times_crawled >= 1:
        print(f"ℹ️ Deleting embeddings for DataSource {data_src_id} ...")
        delete_embeddings(source_instance=data_src)
    DataChunkProcess.objects.filter(data_source=data_src).delete()
        
    
    data_src.crawled_status = DataSource.IN_PROGRESS
    data_src.crawl_start_time = timezone.now()
    data_src.save(update_fields=['crawled_status', 'crawl_start_time'])
    print(f"🕒 DataSource {data_src_id} status set to IN_PROGRESS")
    send_crawl_status_to_channel_layer(ds_id=data_src_id, project_id=data_src.project.id)

    try:
        handlers = {
            DataSource.Uploads: file_handler.handler,
            DataSource.WebURL: web_url_handler.handler,
            DataSource.AWS_S3 : file_handler.handler,
            DataSource.OneDrive: file_handler.handler,
            DataSource.GoogleDrive: file_handler.handler,
            DataSource.SiteMap: sitemap_handler.lambda_handler
        }
        
        handler = handlers.get(data_src.type)
        if not handler:
            raise ValueError(f"No handler found for type {data_src.type} ⚠️")
        
        handler(data_src)
        print(f"✅ Successfully processed DataSource ID: {data_src_id}")
        return {"status": "success"}
        
    except Exception as e:
        data_src.crawled_status = DataSource.ERROR
        data_src.save()
        send_crawl_status_to_channel_layer(ds_id=data_src_id, project_id=data_src.project.id)
        print(f"🔥 Processing failed for DataSource {data_src_id}: {str(e)}")
        print(traceback.format_exc())
        raise e


def process_record(record, **kwargs):
    """Process a single SQS record"""
    try:
        receipt_handle = record['receiptHandle']
        body = json.loads(record.get("body", "{}"))
        event_type = body.get('event_type', 'unknown')
        data_src_id = body.get('data_src_id', None)
        attempt = kwargs.get("attempt", "NA")

        print(f"🚦⛳️⛳️ Processing record | Attempt: {attempt} | Body: {body}")

        if event_type == 'crawler':
            if not data_src_id:
                raise ValueError("Missing data_src_id in message 🛑")
            return process_crawler_event(data_src_id)
        elif event_type == 'recrawler':
            if not data_src_id:
                raise ValueError("Missing data_src_id in message 🛑")
            return process_recrawler_event(data_src_id)
        elif event_type == 'generate_summary':
            return process_generate_summary(body, **kwargs)
            
        else:
            raise ValueError(f"Unknown event_type '{event_type}' ❓")

    except Exception as e:
        print(f"❗ Error processing record: {str(e)}")
        print(traceback.format_exc())
        raise e


def process_generate_summary(body, **kwargs):
    try:
        conversation_id = body.get('conversation_id')
        generate_summary = body.get('generate_summary', True)
        if not conversation_id:
            raise ValueError("Missing conversation_id in message 🛑")
        

        conversation = ChatConversation.objects.get(id=conversation_id)

        fields_to_update = []
        if generate_summary:
            generated_response = generate_conversation_summary_title(conversation_id)
            if generated_response:
                generated_title = generated_response.get('title')
                generated_summary = generated_response.get('summary')
                generated_sentiment = generated_response.get('sentiment', None)

                if generated_title:
                    conversation.conversation_name = generated_title
                    fields_to_update.append('conversation_name')
                if generated_summary:
                    conversation.summary = generated_summary
                    fields_to_update.append('summary')
                if generated_sentiment:
                    conversation.sentiment = generated_sentiment
                    fields_to_update.append('sentiment')
        if fields_to_update:
            conversation.save(update_fields=fields_to_update)

        send_to_channel_layer(instance=conversation)
        
        print(f'Conversation {conversation_id} updated successfully.')
    except Exception as e:
        print(f"❗ Error processing generate summary: {str(e)}")
        print(traceback.format_exc())
        raise e

def lambda_handler(event, context):
    records = event.get('Records', [])
    print(f"🚀 Lambda started | Records to process: {len(records)}")

    failed_message_ids = []

    for record in records:
        message_id = record.get('messageId', 'unknown')
        attempt = record.get("attributes", {}).get("ApproximateReceiveCount", "1")

        print(f"📥 Processing message ID: {message_id} | Attempt: {attempt}")

        try:
            result = process_record(record, attempt=attempt)
            print(f"🎯 Message {message_id} processed successfully | Result: {result}")
        except Exception as e:
            print(f"⚡ Message {message_id} failed: {e}")
            failed_message_ids.append(message_id)

    response = {
        'batchItemFailures': [
            {'itemIdentifier': mid} for mid in failed_message_ids
        ]
    }

    if failed_message_ids:
        print(f"🔁 Returning {len(failed_message_ids)} failed message(s) for retry")
    else:
        print("✅ All messages processed successfully")

    print(f"🏁 Lambda completed")
    return response


if __name__ == "__main__":
    test_event = {
        "Records": [
            {
                "messageId": "test-1",
                "receiptHandle": "test-receipt-handle",
                "body": json.dumps(
                    # {
                    #     'event_type': 'generate_summary',
                    #     'conversation_id': '2a928170-ce9b-454e-b359-9cfe35de02ac',
                    #     'generate_summary': True,
                    # }
                    {
                        'event_type': 'crawler',
                        'data_src_id': 	626,
                    }
                ),
            }
        ]
    }

    result = lambda_handler(test_event, {})
    print(f"📝 Final result: {result}")
