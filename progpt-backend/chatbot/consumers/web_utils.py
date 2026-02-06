from progpt_backend.common_langcain_qa import CONNECTION_STRING, embedding_object
from langchain_community.vectorstores.pgvector import PGVector
from langchain_openai import AzureChatOpenAI
from django.conf import settings
from typing import Optional
from sentence_transformers import CrossEncoder
from langchain.prompts import PromptTemplate
from progpt_backend.prompts import AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY
from functools import lru_cache
from projects.models import DataSource
import os
import mimetypes
from progpt_backend.aws import S3
from asgiref.sync import sync_to_async


s3_instance = S3()

_cross_encoder_instance: Optional[CrossEncoder] = None


@lru_cache(maxsize=128)
def get_retriever(organization_id: str, project_id_list: tuple = None):
    embedding = embedding_object()

    vector_store = PGVector(connection_string=CONNECTION_STRING, collection_name=organization_id, embedding_function=embedding, use_jsonb=True)

    search_kwargs = {"k": 20}

    if project_id_list:
        # Ensure it's always treated as an iterable of full IDs, not characters
        if isinstance(project_id_list, (str, int)):
            project_ids = [str(project_id_list)]
        else:
            project_ids = [str(pid) for pid in project_id_list]

        search_kwargs["filter"] = {"project_id": {"$in": project_ids}}

    return vector_store.as_retriever(search_kwargs=search_kwargs)

    # return vector_store.as_retriever(search_kwargs=search_kwargs)


@lru_cache(maxsize=None)
def get_llm():
    return AzureChatOpenAI(
        model="gpt-4.1-mini",
        temperature=0,
        openai_api_key=settings.AZURE_API_KEY,
        deployment_name="gpt-4.1-mini",
        azure_endpoint=settings.AZURE_ENDPOINT,
        openai_api_version="2024-12-01-preview",
        openai_api_type='azure',
        streaming=True,
    )


def get_cross_encoder() -> CrossEncoder:
    """
    Lazy-loads and returns the CrossEncoder instance.
    """
    global _cross_encoder_instance
    if _cross_encoder_instance is None:
        _cross_encoder_instance = CrossEncoder('cross-encoder/ms-marco-TinyBERT-L-2-v2')
    return _cross_encoder_instance


def get_prompt_instance():
    return PromptTemplate(template=AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY, input_variables=['chat_history', 'context', 'custom_persona', 'query'])


@sync_to_async
def generate_citation(ranked_docs=None, confidence_threshold=-3):
    source_list, page_data, rows, page_names = [], [], set(), set()
    project_id, data_source_id = '', ''
    seen_pages = set()  # Track unique (source, page_number) combinations

    if ranked_docs:
        for doc in ranked_docs:
            score = doc.metadata.get('score', None)
            if score is not None and score >= confidence_threshold:
                source = doc.metadata.get('source', '')
                source_list.append(source)

                page_entry = {'source': source, 'score': score}

                if 'page_number' in doc.metadata:
                    page_number = doc.metadata.get('page_number', 0) + 1
                    page_entry['page_number'] = page_number

                    # Only add if this (source, page_number) combination hasn't been seen
                    page_key = (source, page_number)
                    if page_key not in seen_pages:
                        seen_pages.add(page_key)
                        page_data.append(page_entry)
                else:
                    page_data.append(page_entry)

                if 'row' in doc.metadata:
                    rows.add(doc.metadata.get('row', 0) + 2)

                if 'page_name' in doc.metadata:
                    page_names.add(doc.metadata.get('page_name', ''))

                if not data_source_id:
                    data_source_id = doc.metadata.get('data_source_id', '')
                if not project_id:
                    project_id = doc.metadata.get('project_id', '')

    # Sort page_data by score in descending order
    page_data.sort(key=lambda x: x['score'], reverse=True)

    response = {'citation': source_list[0] if source_list else '', 'page': page_data, 'row': sorted(rows), 'page_name': list(page_names), 'all_sources': source_list, 'data_source_id': data_source_id, 'project_id': project_id}

    try:
        data_instance = DataSource.objects.get(id=data_source_id)
        data_source_type = data_instance.type

        if data_instance.type == DataSource.Uploads:
            file_name = os.path.basename(response['citation'])
            mime_type, _ = mimetypes.guess_type(file_name)
            profile_path = s3_instance.presigned_url(f'{project_id}/{file_name}', 'projects', 'inline', mime_type)
            response['file_name'] = file_name
            response['file_url'] = profile_path

            # Add file_url to each page entry based on its specific source
            for page_entry in response['page']:
                page_file_name = os.path.basename(page_entry['source'])
                page_mime_type, _ = mimetypes.guess_type(page_file_name)
                page_entry['file_url'] = s3_instance.presigned_url(f'{project_id}/{page_file_name}', 'projects', 'inline', page_mime_type)
        elif data_instance.type == DataSource.File_Attachment:
            file_name = os.path.basename(data_instance.data_url)
            mime_type, _ = mimetypes.guess_type(file_name)
            presigned_url = s3_instance.presigned_url(profile_img=None, filepath=None, content_disposition='inline', content_type=mime_type, key=data_instance.data_url)
            response['file_name'] = file_name
            response['file_url'] = presigned_url

            # Add file_url to each page entry
            for page_entry in response['page']:
                page_entry['file_url'] = presigned_url
        else:
            response['file_name'] = response['citation']
            response['file_url'] = response['citation']

            # Add file_url to each page entry
            for page_entry in response['page']:
                page_entry['file_url'] = response['citation']

    except DataSource.DoesNotExist:
        data_source_type = None
    except Exception:
        data_source_type = None
        response['citation'] = None
        response['data_source_id'] = None

    if data_source_type in [DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
        response.pop('citation', None)

    return response
