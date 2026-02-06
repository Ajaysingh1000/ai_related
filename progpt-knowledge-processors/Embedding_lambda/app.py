import json
import os
import shutil
import boto3
import time
from datetime import datetime
import django
from botocore.exceptions import ClientError
from typing import List

# --- Django Setup ---
print("🚀 Initializing Django...")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")
django.setup()
print("✅ Django setup complete.")

# --- Model Imports ---
from progpt_backend.apps.db_models.models import ProjectsProject as Project, ProjectsDatasource as DataSource, ProjectsDatachunkprocess as DataChunkProcess, AccountsProfile as Profile
from utils import documentize_texts_and_count_tokens, get_or_create_datasource_instance_dir, send_crawl_status_to_channel_layer, VECTOR_DB_CONNECTION_STRING

# --- Updated LangChain Imports ---
from langchain_openai import OpenAIEmbeddings, AzureOpenAIEmbeddings
from langchain_community.vectorstores.pgvector import PGVector

# --- Environment Variables & Constants ---
TIMEOUT_BUFFER = int(os.environ.get("TIMEOUT_BUFFER", 30000))  # 30-second buffer
Q3_EMBEDDING_SQS = os.environ.get("Q3_EMBEDDING_SQS")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
AZURE_API_KEY = os.environ.get("AZURE_API_KEY")
AZURE_ENDPOINT = os.environ.get("AZURE_ENDPOINT")
ENVIRONMENT = os.environ.get("ENV", "prod")

# Initialize SQS client once
sqs_client = boto3.client("sqs", region_name="ap-south-1")


# --- Custom Exceptions ---
class TransientError(Exception):
    """An exception for errors that are temporary and should be retried by SQS."""

    pass


class PermanentError(Exception):
    """An exception for errors that are persistent and should NOT be retried."""

    pass


# --- Main Handler ---


def lambda_handler(event, context):
    """
    AWS Lambda handler for SQS messages. Handles batches, timeouts, and failures gracefully.
    """
    batch_item_failures = []
    all_records = event.get('Records', [])

    for i, record in enumerate(all_records):
        message_id = record.get('messageId')

        try:
            message_body = json.loads(record.get('body', '{}'))
            attempt = record.get("attributes", {}).get("ApproximateReceiveCount", "1")
            print(f"\n🐣 Processing Message ID: {message_id} Attempt: {attempt}, message_body: {message_body} ")

            # The core logic is delegated to this function.
            # It returns a status indicating how the main handler should proceed.
            result_status = process_single_message(message_body, context)

            # --- Handle the result from the processing function ---

            if result_status == 'SUCCESS':
                # The message was processed completely. Do nothing and let it be deleted.
                print(f"✅ Message {message_id} processed successfully.")

            elif result_status == 'PERMANENT_FAILURE':
                # The message is unprocessable (e.g., DataSource not found).
                # Log it and let it be deleted from the queue without retrying.
                print(f"🗑️ Message {message_id} resulted in a permanent failure. Discarding.")

            elif result_status == 'TIMEOUT':
                # The task was long-running and successfully re-queued itself to continue later.
                # The original message's job is done and should NOT be retried.
                print(f"✅ Message {message_id} timed out gracefully and re-queued its continuation.")

                # Now, handle the OTHER messages in the batch that were not touched.
                # Make them visible again quickly instead of waiting for the full visibility timeout.
                remaining_records = all_records[i + 1 :]
                if remaining_records:
                    handle_remaining_batch_items(remaining_records)

                # Stop processing this invocation.
                break

        except (TransientError, Exception) as e:
            # This block catches retryable errors from process_single_message OR unexpected crashes.
            # In line with your request, we ALWAYS report the failure back to SQS.
            # The SQS queue's Redrive Policy (maxReceiveCount) will handle moving the
            # message to the DLQ after enough failed attempts.
            print(f"🚨 [RETRYABLE FAILURE] Unhandled error on message {message_id}: {e}. Marking for SQS retry/DLQ.")
            batch_item_failures.append({"itemIdentifier": message_id})

    return {"batchItemFailures": batch_item_failures}


# --- Core Logic ---


def process_single_message(message_body: dict, context) -> str:
    """
    Processes a single SQS message for embedding.
    Returns a status string: 'SUCCESS', 'TIMEOUT', or 'PERMANENT_FAILURE'.
    """
    data_source_id = message_body.get("data_source_id")
    model_id = message_body.get("model_id", 2)
    start_from_chunk_id = message_body.get("start_from", None)

    try:
        data_source_instance = DataSource.objects.select_related('project__organization').get(id=data_source_id)
        project_instance = data_source_instance.project
    except DataSource.DoesNotExist:
        print(f"⚠️ DataSource ID {data_source_id} not found. This is a permanent failure.")
        return 'PERMANENT_FAILURE'

    vector_store = VectorStore(model_id=model_id, organization_id=project_instance.organization.id)

    # Build the query for data chunks that are ready to be processed
    ready_chunks_query = DataChunkProcess.objects.filter(data_source=data_source_instance, status__in=[DataChunkProcess.READY, DataChunkProcess.ERROR]).order_by('id')

    if start_from_chunk_id:
        ready_chunks_query = ready_chunks_query.filter(id__gte=start_from_chunk_id)

    ready_chunks = list(ready_chunks_query)

    if not ready_chunks:
        print(f"✅ No new data chunks found for data_source_id: {data_source_id}. Marking as complete.")
        data_source_instance.crawled_status = DataSource.OK
        data_source_instance.save(update_fields=['crawled_status'])
        return 'SUCCESS'

    failed_chunks_count = 0
    total_tokens = 0

    for chunk in ready_chunks:
        # Checkpoint: Check for timeout BEFORE processing each chunk
        if context.get_remaining_time_in_millis() < TIMEOUT_BUFFER:
            print(f"⏳ Lambda is running out of time. Re-queuing task to continue from chunk {chunk.id}.")
            requeue_task(data_source_id, model_id, chunk.id)
            return 'TIMEOUT'

        try:
            if not chunk or not chunk.result_data:
                print(f"🤷‍♀️ Skipping empty or invalid chunk object: {chunk.id if chunk else 'N/A'}")
                continue

            docs, tokens = documentize_texts_and_count_tokens(chunk.result_data, project_id=str(project_instance.pk))
            if docs:
                print(f"📚 Adding {len(docs)} documents.")
                print(docs[0].page_content[:100])
                vector_store.add_documents_with_retry(docs)
                total_tokens += tokens

            chunk.status = DataChunkProcess.OK
            chunk.save(update_fields=['status'])

        except Exception as e:
            # Distinguish between errors that should be retried and those that should not.
            is_transient = isinstance(e, TransientError)

            chunk.status = DataChunkProcess.ERROR
            chunk.error = str(e)[:1024]
            chunk.save(update_fields=['status', 'error'])
            failed_chunks_count += 1

            if is_transient:
                # If a chunk has a transient error (like a rate limit), we want to retry the WHOLE SQS message later.
                # To do this, we re-raise the exception to be caught by the main handler.
                print(f"🔁 Transient error on chunk {chunk.id}: {str(e)}. Raising to retry the SQS message.")
                raise e
            else:
                # If it's a permanent error, we log it, mark the chunk as failed, and continue to the next chunk.
                print(f"❌ Permanent error on chunk {chunk.id}: {str(e)}. Continuing to next chunk.")

    # After processing all chunks, update the final status of the data source
    update_data_source_status(data_source_instance, failed_chunks_count, total_tokens)

    if failed_chunks_count == 0:
        cleanup_directory(data_source_instance)

    return 'SUCCESS'


# --- Helper & Utility Classes/Functions ---


def handle_remaining_batch_items(remaining_records: List[dict]):
    """
    For a timed-out batch, this makes the unprocessed messages visible again quickly
    using a single, safe batch API call.
    """
    print(f"⚡️ Making {len(remaining_records)} remaining message(s) visible via batch API.")

    entries = [{'Id': rec['messageId'], 'ReceiptHandle': rec['receiptHandle'], 'VisibilityTimeout': 30} for rec in remaining_records]  # New, shorter timeout in seconds

    try:
        response = sqs_client.change_message_visibility_batch(QueueUrl=Q3_EMBEDDING_SQS, Entries=entries)
        if response.get('Failed'):
            print(f"🚦 Some messages could not have their visibility changed: {response['Failed']}")
    except Exception as e:
        print(f"🚦 Error calling change_message_visibility_batch. Unprocessed messages will become visible after the original timeout. Error: {e}")


class VectorStore:
    def __init__(self, model_id: int, organization_id):
        self.db = None
        self.embedding_model = self._get_embedding_model(model_id)
        self.collection_name = str(organization_id)
        self.MAX_RETRIES = 5
        self.db = None
        self._initialize_connection()
        print(f"🤖 Embedding model initialized. {self.db}")

    def _get_embedding_model(self, model_id: int = 2):
        model_lookup = {1: OpenAIEmbeddings(model="text-embedding-ada-002", api_key=OPENAI_API_KEY), 2: AzureOpenAIEmbeddings(model="text-embedding-3-small", api_key=AZURE_API_KEY, api_version="2024-08-01-preview", azure_endpoint=AZURE_ENDPOINT)}
        if model_id not in model_lookup:
            raise PermanentError(f"Unsupported or invalid model_id: {model_id}")
        print(f"🤖 Using embedding model ID: {model_id}")
        return model_lookup[model_id]

    def _initialize_connection(self):
        # should_pre_delete = (ENVIRONMENT in {'dev', 'local'})
        # if should_pre_delete:
        #     print(f"Running in DEV environment. Pre-deleting collection: {self.collection_name}")

        try:
            self.db = PGVector(embedding_function=self.embedding_model, connection_string=VECTOR_DB_CONNECTION_STRING, collection_name=self.collection_name)
            # print(self.db, self.embedding_model, VECTOR_DB_CONNECTION_STRING, self.collection_name)
            print(f"✅ Vector store connection initialized for collection: {self.collection_name}")

        except Exception as e:
            print(f"❌ Failed to initialize vector store connection: {e}")
            raise PermanentError("VectorStoreConnectionFailed") from e

    def add_documents_with_retry(self, documents: List, base_delay=2):
        if not documents:
            print("🤷‍♀️ No documents provided for vectorization.")
            return
        attempt = 0
        while attempt < self.MAX_RETRIES:
            try:
                self.db.add_documents(documents=documents)
                print(f"✅ Successfully added {len(documents)} documents to collection '{self.collection_name}'.")
                return
            except Exception as e:
                error_str = str(e).lower()
                if "rate limit" in error_str or "too many requests" in error_str or "429" in error_str:
                    attempt += 1
                    if attempt >= self.MAX_RETRIES:
                        print(f"❌ Rate limit exceeded after {self.MAX_RETRIES} attempts.")
                        raise TransientError("RateLimitExceeded") from e
                    delay = (base_delay * 2**attempt) + (hash(os.urandom(1)) % 1000 / 1000.0)  # Jitter
                    print(f"⏳ Rate limit hit. Retrying in {delay:.2f} seconds... (Attempt {attempt}/{self.MAX_RETRIES})")
                    time.sleep(delay)
                else:
                    print(f"❌ Failed to add documents to vector store: {e}")
                    raise PermanentError(f"VectorizationFailed: {e}") from e


def requeue_task(data_source_id: int, model_id: int, start_from_chunk_id: int):
    """Sends a new SQS message to continue processing from a specific chunk."""
    if not Q3_EMBEDDING_SQS:
        print("❌ Q3_EMBEDDING_SQS environment variable not set. Cannot re-queue task.")
        raise PermanentError("ConfigurationError: Q3_EMBEDDING_SQS missing.")

    new_message_body = {"data_source_id": data_source_id, "model_id": model_id, "start_from": start_from_chunk_id}
    try:
        sqs_client.send_message(QueueUrl=Q3_EMBEDDING_SQS, MessageBody=json.dumps(new_message_body))
        print(f"✅ Successfully re-queued task for data_source_id {data_source_id} starting from chunk {start_from_chunk_id}")
    except ClientError as e:
        print(f"❌ Failed to send message to SQS: {e}")
        raise TransientError("SQSRequeueFailed") from e


def update_data_source_status(data_source_instance, failed_chunks, total_tokens):
    """Updates the final status of the data source."""
    # ✅ RESOLVED: Bug where status could be OK even with failures.
    if failed_chunks > 0:
        data_source_instance.crawled_status = DataSource.ERROR
        print(f"🔴 Marking data source {data_source_instance.id} as ERROR due to {failed_chunks} failed chunks.")
    else:
        data_source_instance.crawled_status = DataSource.OK
        print(f"🟢 Marking data source {data_source_instance.id} as OK.")

    data_source_instance.times_crawled += 1
    data_source_instance.updated_at = datetime.now()
    data_source_instance.crawl_end_time = datetime.now()
    data_source_instance.save(update_fields=['crawled_status', 'updated_at', 'crawl_end_time', 'times_crawled'])
    print(f'✅🛶, before:: channel layer ')
    send_crawl_status_to_channel_layer(ds_id=data_source_instance.id, project_id=data_source_instance.project.id)
    print(f'✅🛶, before:: channel layer ')
    if total_tokens > 0:
        try:
            words_used = (total_tokens) * (4 / 3)
            # Assuming the Profile model has a 'user' field that is a ForeignKey to the User model
            profile_instance = Profile.objects.get(id=data_source_instance.project.organization.owner)
            profile_instance.no_of_content = int(profile_instance.no_of_content) + int(words_used)
            profile_instance.save(update_fields=['no_of_content'])
            print(f"🪙 Updated token usage for profile {profile_instance.id}.")
        except Profile.DoesNotExist:
            print(f"❌ Profile not found for owner of data source {data_source_instance.id}")
        except Exception as e:
            print(f"❌ Failed to update billing profile: {e}")


def cleanup_directory(data_source_instance: DataSource):
    """Deletes temporary data directory after successful processing."""
    try:
        dir_path = get_or_create_datasource_instance_dir(data_source_instance)
        if os.path.exists(dir_path):
            shutil.rmtree(dir_path)
            print(f"🧹 Successfully cleaned up directory for data source {data_source_instance.id}")
    except Exception as e:
        print(f"❌ Cleanup failed for data source {data_source_instance.id}: {e}")


# ... (Test runner can be kept for local development) ...
if __name__ == "__main__":
    print("\n--- Running Local Test ---")
    test_event = {"Records": [{"messageId": "local-test-1", "receiptHandle": "local-receipt", "body": json.dumps({"data_source_id": 626, "model_id": 2, "start_from": None}), "attributes": {"ApproximateReceiveCount": "1"}}]}

    class MockContext:
        def get_remaining_time_in_millis(self):
            # Simulate plenty of time
            return TIMEOUT_BUFFER + 60000

    lambda_handler(test_event, context=MockContext())
    print("\n--- Local Test Finished ---")
