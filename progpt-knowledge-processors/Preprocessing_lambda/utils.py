import os
import traceback
import boto3
import psycopg2
import ast
import re
import traceback
import json
from typing import List, Union, Optional
from cryptography.fernet import Fernet

from langchain_openai import ChatOpenAI, AzureChatOpenAI

AZURE_API_KEY = os.environ.get("AZURE_API_KEY")
AZURE_ENDPOINT = os.environ.get("AZURE_ENDPOINT")


from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsProject as Project,
    ProjectsDatachunkprocess as DataChunkProcess,
    ChatbotChatconversation as ChatConversation,
    ChatbotChatmessage as ChatMessage,
)
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

ENVIRONMENT = os.environ.get("ENVIRONMENT", "development")
EFS_MOUNT = os.environ.get('EFS_MOUNT', '/mnt/efs')
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID_LAMBDA")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY_LAMBDA")
AWS_REGION = os.environ.get("AWS_REGION_LAMBDA")
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME")
print(f"AWS_ACCESS_KEY_ID: {AWS_ACCESS_KEY_ID}, AWS_SECRET_ACCESS_KEY: {AWS_SECRET_ACCESS_KEY}, AWS_REGION: {AWS_REGION}, AWS_STORAGE_BUCKET_NAME: {AWS_STORAGE_BUCKET_NAME}")


class S3:
    def __init__(self, aws_access_key_id=None, aws_secret_access_key=None, region_name=None, bucket_name=None):
        self.s3_client = boto3.client(
            "s3",
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            region_name=region_name,
        )
        self.bucket_name = bucket_name
        print(f"[S3] Initialized with bucket: aws_access_key_id: {aws_access_key_id}, aws_secret_access_key: {aws_secret_access_key}, region_name: {region_name}, bucket_name: {bucket_name}")

    def delete(self, pattern, filepath, Key=None):
        try:
            key = Key or f"{ENVIRONMENT}/{filepath}/{pattern}"
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=key)
            print(f"[S3] Deleted {key}")
        except Exception as e:
            print(f"[S3] Error deleting {pattern}: {e}")

    def get_obj_from_s3(self, data_src_instance, folder_name="projects", Key=None):
        try:
            key = Key or f"{ENVIRONMENT}/{folder_name}/{data_src_instance.project_id}/{data_src_instance.name}"

            print(f'[s3] Downloading  bucket: {self.bucket_name}, key: {key}')
            return self.s3_client.get_object(Bucket=self.bucket_name, Key=key)
        except Exception as e:
            print(f"[S3] Error downloading {data_src_instance.name}: {e}")
            raise

    def download_file_from_s3(self, data_src_instance, folder_name="projects", Key=None, download_path=None):
        try:
            key = Key or f"{ENVIRONMENT}/{folder_name}/{data_src_instance.project_id}/{data_src_instance.name}"

            # print(f"AWS_ACCESS_KEY_ID: {AWS_ACCESS_KEY_ID}, AWS_SECRET_ACCESS_KEY: {AWS_SECRET_ACCESS_KEY}, AWS_REGION: {AWS_REGION}, AWS_STORAGE_BUCKET_NAME: {AWS_STORAGE_BUCKET_NAME}")

            print(f'[s3] Downloading file from bucket: {self.bucket_name}, key: {key}')
            return self.s3_client.download_file(Bucket=self.bucket_name, Key=key, Filename=download_path)
        except Exception as e:
            print(f"[S3] Error downloading file {data_src_instance.name}: {e}")
            raise

    def copy_file_from_s3(self, data_src_instance, folder_name="projects", Key=None):
        try:
            key = Key or f"{ENVIRONMENT}/{folder_name}/{data_src_instance.project_id}/{data_src_instance.name}"
            destination_key = f'lambda-testing/{data_src_instance.project_id}/{data_src_instance.name}'
            # destination_key = f'{data_src_instance.name}'

            print(f'[s3] Copying file from bucket: {self.bucket_name}, key: {destination_key}')

            return self.s3_client.copy_object(Bucket='progpt-staging', CopySource={'Bucket': self.bucket_name, 'Key': key}, Key=destination_key)
        except Exception as e:
            print(f"[S3] Error copying file {data_src_instance.name}: {e}")
            raise


def get_s3_instance(data_source_instance):
    try:
        print('--- Inside get_s3_instance ---')
        if data_source_instance and data_source_instance.type == DataSource.AWS_S3:
            print('--- Inside get_s3_instance: AWS_S3 ---')
            bucket_data = data_source_instance.bucket_data
            if bucket_data:
                access_key = decrypt_data(bucket_data.aws_access_key_id)
                secret_key = decrypt_data(bucket_data.aws_secret_access_key)
                bucket_name = bucket_data.bucket_name
                return S3(
                    aws_access_key_id=access_key,
                    aws_secret_access_key=secret_key,
                    region_name=bucket_data.aws_region,
                    bucket_name=bucket_data.bucket_name,
                )
            else:
                print('--- Bucket data is None, falling back to default S3 instance ---')

        print('--- Inside get_s3_instance: Default ---')
        return S3(
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION,
            bucket_name=AWS_STORAGE_BUCKET_NAME,
        )
    except Exception as e:
        print(f"Error creating S3 instance: {e}")
        raise

 


def download_file(data_src_instance, s3_instance=None):
    try:
        print(f'-- inside download_file for {data_src_instance.name} --')
        s3_instance = s3_instance or get_s3_instance(data_src_instance)
        file_dir = get_or_create_datasource_instance_dir(data_src_instance)
        file_path = os.path.join(file_dir, data_src_instance.name)

        file_key = None
        if data_src_instance.type == DataSource.AWS_S3:
            file_key = data_src_instance.data_url
        s3_instance.download_file_from_s3(data_src_instance, download_path=file_path, Key=file_key)

        return (
            file_path,
            os.path.basename(file_path),
            os.path.getsize(file_path),
            os.path.splitext(file_path)[1],
        )
    except Exception as e:
        print(f"Error downloading file: {e}")
        traceback.print_exc()
        raise Exception(f"Error downloading file: {e}")


def write_file_to_destination(file_path, binary_file):
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, "wb") as destination:
        for chunk in iter(lambda: binary_file["Body"].read(1024), b""):
            destination.write(chunk)


def get_or_create_datasource_instance_dir(data_source_instance, chunk_folder=False):
    """
    Default: mnt/efs/media/lambda/{project_id}/{data_source_id}
    Chunk:   mnt/efs/media/lambda/{project_id}/{data_source_id}/chunk/***
    """
    try:
        print('--- inside get_or_create_datasource_instance_dir ---')
        base_dir = os.path.join(
            EFS_MOUNT,
            "media/lambda",
            "temp_images",
            str(data_source_instance.project.id),
            f"{data_source_instance.id}",
        )

        print(f"--- base_dir:: {base_dir} ---")

        dir_path = os.path.join(base_dir, "chunk") if chunk_folder else base_dir
        os.makedirs(dir_path, exist_ok=True)
        return dir_path
    except Exception as e:
        print(f"Error creating directory for data source instance: {e}")
        traceback.print_exc()


class Logger:
    """
    Logger class to print messages with a specific log level in color.
    """

    levels = {
        "info": ("\033[94m[INFO]\033[0m", "blue"),
        "warning": ("\033[93m[WARNING]\033[0m", "yellow"),
        "success": ("\033[92m[SUCCESS]\033[0m", "green"),
        "error": ("\033[91m[ERROR]\033[0m", "red"),
        "debug": ("\033[96m[DEBUG]\033[0m", "cyan"),
    }

    @staticmethod
    def log(message, level="info"):
        prefix, _ = Logger.levels.get(level, ("\033[94m[INFO]\033[0m", "blue"))
        print(f"{prefix} {message}")

    @staticmethod
    def info(message):
        Logger.log(message, level="info")

    @staticmethod
    def warning(message):
        Logger.log(message, level="warning")

    @staticmethod
    def success(message):
        Logger.log(message, level="success")

    @staticmethod
    def error(message):
        Logger.log(message, level="error")

    @staticmethod
    def debug(message):
        Logger.log(message, level="debug")


DELETE_EMBEDDINGS_QUERY = """
    DELETE FROM langchain_pg_embedding
    WHERE collection_id = (
        SELECT uuid FROM langchain_pg_collection
        WHERE name = '{name}'
    )
    AND cmetadata->>'data_source_id' = '{data_id}'
    """
DELETE_PROJECT_EMBEDDINGS_QUERY = """
    DELETE FROM langchain_pg_embedding
    WHERE collection_id IN (
        SELECT uuid FROM langchain_pg_collection
        WHERE name = '{name}'
    );
    DELETE FROM langchain_pg_collection
    WHERE name = '{name}';
"""
DB_HOST = os.environ.get('DB_HOST')
DB_NAME = os.environ.get('DB_NAME', 'progpt_db')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'mysecretpassword')
DB_PORT = os.environ.get('DB_PORT', 5432)
DB_USER = os.environ.get('DB_USER', 'postgres')
DB_NAME_EMBEDDINGS = os.environ.get('DB_NAME_EMBEDDINGS', 'vector_db')
DJANGO_SETTINGS_MODULE = os.environ.get('DJANGO_SETTINGS_MODULE', 'progpt_backend.settings')


def delete_embeddings(source_instance: Union[DataSource, Project]):
    """Deletes embeddings for a given DataSource or Project."""
    try:
        if isinstance(source_instance, Project):
            delete_query = DELETE_PROJECT_EMBEDDINGS_QUERY.format(name=source_instance.id)
        else:  # Must be a DataSource
            delete_query = DELETE_EMBEDDINGS_QUERY.format(name=source_instance.project.id, data_id=source_instance.pk)

        with psycopg2.connect(host=DB_HOST, user=DB_USER, password=DB_PASSWORD, database=DB_NAME_EMBEDDINGS, port=DB_PORT) as conn, conn.cursor() as cur:
            cur.execute(delete_query)
            conn.commit()
            print(f'Embeddings deleted successfully: {source_instance}')

    except Exception as e:
        print('Error in delete_embeddings', e)


SECRET_KEY = os.environ.get('ENCRYPTION_KEY')
print(f'SECRET_KEY: {SECRET_KEY}')
cipher_suite = Fernet(SECRET_KEY.encode()) if SECRET_KEY else None


def decrypt_data(encrypted_data: str) -> str:
    """Decrypts the given string using Fernet encryption."""
    if not cipher_suite:
        raise ValueError("Encryption key not found in environment variables")
    return cipher_suite.decrypt(encrypted_data.encode()).decode()


def generate_conversation_summary_title(conversation_id):
    try:
        llm = AzureChatOpenAI(
            api_key=AZURE_API_KEY,
            model='gpt-4o-mini',
            azure_endpoint=AZURE_ENDPOINT,
            openai_api_version="2024-08-01-preview",
        )

        # Fetch all chat messages, ordered by creation time
        all_chat_messages = ChatMessage.objects.filter(conversation_id=conversation_id).order_by('created_at')

        conversation_context = ""
        likes = 0
        dislikes = 0

        for msg in all_chat_messages:
            user_query = msg.user_message.strip() if msg.user_message else ""

            try:
                bot_message = ast.literal_eval(msg.bot_message).get('bot_message', "")
            except (ValueError, SyntaxError, AttributeError):
                bot_message = msg.bot_message or ""

            current_context = f"User query: {user_query}\nBot Response: {bot_message}\n"

            if msg.is_liked or msg.is_disliked:
                feedback = "Like" if msg.is_liked else "Dislike"
                current_context += f"User feedback: {feedback}\n"
                if msg.is_liked:
                    likes += 1
                else:
                    dislikes += 1

            conversation_context += current_context

        # Compute feedback score (-1 to +1)
        total_feedback = likes + dislikes
        feedback_score = (likes - dislikes) / total_feedback if total_feedback > 0 else 0

        # Prepare prompt with feedback score
        prompt = GENERATE_SUMMARY_PROMPT_TEMPLATE.format(conversation=conversation_context, feedback_score=feedback_score)

        # Call LLM
        llm_response = llm.invoke(prompt).content
        response = parse_llm_json(llm_response)

        # Optionally adjust final sentiment score by averaging with feedback
        llm_score = response.get('sentiment', {}).get('score', 0)
        final_score = round((llm_score + feedback_score) / 2, 2)
        response['sentiment']['score'] = final_score
        response['sentiment']['reasoning'].append(f"Adjusted with user feedback score of {feedback_score:.2f}")

        return response

    except Exception as e:
        traceback.print_exc()
        print(f'Error generating summary and title: {str(e)}')
        return None


def parse_llm_json(raw: str):
    """
    Try to load raw as JSON; if that fails, strip any ```json … ``` fences and retry.
    """
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Remove ```json and ``` wrappers (we use DOTALL so we catch newlines)
        cleaned = re.sub(r'^```json\s*', '', raw, flags=re.IGNORECASE)
        cleaned = re.sub(r'\s*```$', '', cleaned)
        # Also strip any leading/trailing whitespace
        cleaned = cleaned.strip()
        return json.loads(cleaned)

def send_to_channel_layer(instance: ChatConversation):
    if instance.status in [ChatConversation.Status.COMPLETED, ChatConversation.Status.SESSION_OUT]:
        if instance.summary or instance.summary != '':
            channel_layer = get_channel_layer()
            async_to_sync(channel_layer.group_send)(
                f"live_conversation_{instance.id}",
                {
                    "type": "summary.generated",
                    "data": {
                        'conversation_id': str(instance.id),
                        'project_name': instance.project.name,
                        'project_id': str(instance.project.id),
                        'status': instance.get_status_display(),
                        'channel': instance.get_channel_display(),
                        'started_on': str(instance.created_at.isoformat()),
                        'ended_on': str(instance.updated_at.isoformat()) if instance.status != ChatConversation.Status.LIVE else None,
                        'summary': instance.summary,
                        'title': instance.conversation_name,
                        'sentiment': instance.sentiment,
                        'has_summary': True if instance.summary else False,
                    },
                },
            )
    print(f'signal for conversation live: {instance.id}')
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"external_conversation_list_{instance.project.id}",
        {
            "type": "conversation.update",
            "data": {
                "conversation_id": str(instance.id),
                "username": instance.name_show,
                "title": instance.conversation_name,
                'started_on': instance.created_at.isoformat() if instance.created_at else None,
                'last_active_on': instance.updated_at.isoformat() if instance.updated_at else None,
                'summary': instance.summary,
                "status": instance.get_status_display(),
                "channel": instance.get_channel_display(),
            },
        },
    )


GENERATE_SUMMARY_PROMPT_TEMPLATE = '''
You are analyzing chatbot conversations for a RAG-based AI query tool.
Each message consists of:
1. User Query
2. Bot Response
3. (Optional) User Feedback (Like/Dislike)

Given the full conversation and a feedback score based on likes vs dislikes ({feedback_score:+.2f}):
- Generate a Title capturing the main topic.
- Write a Summary (limit 100 words).
- Analyze Sentiment:
  - Overall sentiment (positive, negative, neutral, slightly positive, slightly negative) and score (-1 to +1), taking the feedback score into account.
  - Reasoning with max 4 concise points.

Respond in the following JSON format:
{{
  "title": "Your generated title here",
  "summary": "Short summary of the conversation.",
  "sentiment": {{
    "overall_sentiment": "positive/negative/etc.",
    "score": 0.8,
    "reasoning": [
      "Point 1 about user tone",
      "Point 2 about bot helpfulness",
      "Point 3 about feedback",
      "Point 4 about overall flow"
    ]
  }}
}}

Conversation:
{conversation}
'''


def send_crawl_status_to_channel_layer(project_id, ds_id):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(f"project_crawl_status_{project_id}", {"type": "notify.crawl.status.update", "ds_id": ds_id})

