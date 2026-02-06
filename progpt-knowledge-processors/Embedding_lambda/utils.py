import os
import json
import traceback
import logging
import tiktoken
from langchain_core.documents import Document
from langchain_community.vectorstores.pgvector import PGVector



# --- Model Imports ---
# Make sure these are correctly imported from your Django project
from progpt_backend.apps.db_models.models import ( ProjectsDatasource as DataSource,)

logger = logging.getLogger(__name__)

OPENAI_TOKENIZER_MODEL = 'cl100k_base'
DATABASE_USER = os.environ.get('DB_USER')
DATABASE_PASSWORD = os.environ.get('DB_PASSWORD')
DATABASE_HOST = os.environ.get('DB_HOST')
DATABASE_PORT = os.environ.get('DB_PORT')
DATABASE_NAME_EMBEDDINGS = os.environ.get('DB_NAME_EMBEDDINGS')
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
AZURE_API_KEY = os.environ.get('AZURE_API_KEY')
AZURE_ENDPOINT = os.environ.get('AZURE_ENDPOINT')
VECTOR_DB_CONNECTION_STRING = f'postgresql://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}/{DATABASE_NAME_EMBEDDINGS}'
EFS_MOUNT = os.environ.get('EFS_MOUNT', '/mnt/efs')
# A simple cache for tokenizers to avoid re-initializing on every call
_tokenizer_cache = {}

def get_tokenizer(model_name: str = OPENAI_TOKENIZER_MODEL):
    """Gets a tiktoken tokenizer, caching it for performance."""
    if model_name not in _tokenizer_cache:
        try:
            _tokenizer_cache[model_name] = tiktoken.get_encoding(model_name)
        except Exception as e:
            logger.error(f"Failed to get tokenizer for model {model_name}: {e}")
            raise
    return _tokenizer_cache[model_name]

def count_tokens(text: str) -> int:
    """Counts tokens in a given text using a cached tokenizer."""
    if not isinstance(text, str) or not text:
        return 0
    try:
        tokenizer = get_tokenizer()
        return len(tokenizer.encode(text))
    except Exception as e:
        logger.error(f"Error tokenizing text: {e}")
        return 0 # Return 0 instead of raising to avoid failing the whole process for one bad text

def documentize_texts_and_count_tokens(jsonified_data: str, project_id: str) -> tuple[list[Document], int]:
    """
    Parses a JSON string into a list of LangChain Documents and counts the total tokens.
    """
    total_tokens = 0
    documents: list[Document] = []

    try:
        data_list = json.loads(jsonified_data)
        if not isinstance(data_list, list):
            logger.warning("JSON data is not a list, cannot documentize.")
            return [], 0
            
        for item in data_list:
            # Assumes item is a dict with 'page_content' and 'metadata' keys
            if 'metadata' not in item:
                item['metadata'] = {}
            item['metadata']['project_id'] = project_id
            doc = Document(**item)
            documents.append(doc)
            total_tokens += count_tokens(doc.page_content)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON for documentization: {str(e)}")
        # Raise the error as this indicates corrupted data chunk
        raise ValueError(f"Invalid JSON data provided: {e}") from e
    except TypeError as e:
        logger.error(f"Error creating Document object. Check dictionary keys: {e}")
        raise ValueError(f"Mismatched data for Document creation: {e}") from e

    return documents, total_tokens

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
            str(data_source_instance.project.id),
            str(data_source_instance.id)
        )

        print(f"--- base_dir:: {base_dir}  delete direct project file ---")

        
        return base_dir
    except Exception as e:
        print(f"Error creating directory for data source instance: {e}")
        traceback.print_exc()
        raise e
def add_documents_to_vector_store(embedding_model, documents: list[Document], project_id: int) -> None:
    """
    Connects to the PGVector store and performs a bulk insert of documents.
    This is significantly more efficient than single insertions.
    """
    if not documents:
        logger.warning(f"No documents provided for vectorization for project {project_id}.")
        return

    collection_name = str(project_id)
    logger.info(f"Performing bulk insert of {len(documents)} documents into collection '{collection_name}'.")
    
    try:
        # PGVector.from_documents handles connection, embedding, and insertion in one go.
        # It is designed for this kind of bulk operation.
        PGVector.from_documents(
            embedding=embedding_model,
            documents=documents,
            collection_name=collection_name,
            connection_string=VECTOR_DB_CONNECTION_STRING,
        )
        logger.info(f"Successfully added documents to collection '{collection_name}'.")
    except Exception as e:
        logger.error(f"Failed to vectorize and store documents for project {project_id}: {str(e)}")
        raise

# class VectorStore:

#     def __init__(self, connection_string: str, embedding_model, model_id):
#         try:
#             embedding_model = self.get_embedding_model(model_id)
#             self.db = PGVector(
#                 embedding_function=embedding_model,
#                 connection_string=connection_string,
#                 embedding_function=get_embedding_model(),
#                 collection_name=VECTOR_DB_CONNECTION_STRING
#             )
#         except Exception as e:
#             logger.error(f"Failed to initialize vector store: {str(e)}")
#             raise
#     def add_documents
# # 15 
#     def get_embedding_model(self, model_id: int):
        
#         model_lookup = {

#             1: OpenAIEmbeddings(
#             model="text-embedding-ada-002",
#             api_key=settings.OPENAI_API_KEY,
#         ), 

#         2: AzureOpenAIEmbeddings(
#             model="text-embedding-ada-002",
#             api_key=settings.AZURE_API_KEY,
#             api_version="2024-08-01-preview",
#             azure_endpoint=settings.AZURE_ENDPOINT,
#         )
#         }
        
#         return model_lookup.get(int(model_id), raise ValueError(f"Unsupported model_id: {model_id}"))

        
#     def add_documents(self, documents: list[Document], project_id: int):
#         """
#         Adds documents to the vector store for a specific project.
#         """
#         if not documents:
#             logger.warning(f"No documents provided for vectorization for project {project_id}.")
#             return

#         collection_name = str(project_id)
#         logger.info(f"Performing bulk insert of {len(documents)} documents into collection '{collection_name}'.")

#         try:
#             self.db.add_documents(
#                 documents=documents,
#                 collection_name=collection_name
#             )
#             logger.info(f"Successfully added documents to collection '{collection_name}'.")
#         except Exception as e:
#             logger.error(f"Failed to vectorize and store documents for project {project_id}: {str(e)}")
#             raise
# # You would need to define these functions based on your application's logic
# def get_embedding_model(model_id: int):
#     # Placeholder: Implement your logic to get the embedding model instance
#     # from utils import get_embedding_transformers
#     # return get_embedding_transformers(model_id=model_id)
#     pass

# def log_event(data_source, event_type, has_error, **kwargs):
#     # Placeholder: Implement your event logging logic
#     logger.info(f"Logging event '{event_type}' for data_source {data_source.id}. Error: {has_error}")
#     pass
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
def send_crawl_status_to_channel_layer(project_id, ds_id):
    
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(f"project_crawl_status_{project_id}", {"type": "notify.crawl.status.update", "ds_id": ds_id})
    print(f'Send::➡️➡️, {project_id}, {ds_id}')

class CrawlingState:
    # Placeholder: Define your crawling states
    CRAWLING = "CRAWLING"
    RECRAWLING = "RECRAWLING"