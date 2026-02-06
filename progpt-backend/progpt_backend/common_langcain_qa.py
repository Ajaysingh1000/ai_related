import logging
import asyncio
import requests
import traceback
import ast
import os
import io
import json
import base64
import tiktoken
import glob
import re
import psycopg2
import time
import urllib
import numpy as np
import openai
import difflib
import subprocess
from django.utils import timezone
from django.core.mail import EmailMessage
from django.views.decorators.csrf import csrf_exempt
from urllib.parse import quote_plus, urlparse, urljoin
from langchain.text_splitter import (
    RecursiveCharacterTextSplitter,
    CharacterTextSplitter,
    TokenTextSplitter,
)
from sentence_transformers import CrossEncoder
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch

# from crawl4ai.web_crawler import WebCrawler
import tempfile
import pandas as pd
import uuid
import matplotlib.pyplot as plt
from langchain_community.document_loaders import LLMSherpaFileLoader
from langchain_community.utilities.sql_database import SQLDatabase
from langchain_community.tools import DuckDuckGoSearchRun
from sklearn.metrics.pairwise import cosine_similarity
from chatbot.models import Embedding_liked
from pgvector.django import CosineDistance

# from accounts.llmsherpa.llmsherpa.readers import LayoutPDFReader
from langchain.prompts import PromptTemplate, ChatPromptTemplate
from langchain_community.document_loaders import CSVLoader
from langchain_community.document_loaders import UnstructuredPowerPointLoader
from langchain.chains import LLMChain, ConversationalRetrievalChain, RetrievalQA
from langchain.agents import Tool, initialize_agent
from langchain.memory import ConversationBufferMemory
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from langchain_community.chat_message_histories import PostgresChatMessageHistory
from langchain_openai import OpenAIEmbeddings, ChatOpenAI, AzureOpenAIEmbeddings, AzureChatOpenAI
from pdf2image import convert_from_path
from langchain_community.vectorstores.pgvector import PGVector
from langchain_community.document_loaders.recursive_url_loader import (
    RecursiveUrlLoader,
    Document,
)
from langchain_community.document_loaders.image import UnstructuredImageLoader
from langchain_community.document_loaders import (
    UnstructuredExcelLoader,
    UnstructuredWordDocumentLoader,
    TextLoader,
    ConfluenceLoader,
    PDFPlumberLoader,
    WebBaseLoader,
    Docx2txtLoader,
)
from PyPDF2 import PdfReader, PdfWriter
from bs4 import BeautifulSoup as Soup
from datetime import datetime
from typing import List, Optional, Callable, Sequence, Union, Iterator, Set
from uuid import UUID
from accounts.models import User
from projects.models import DataSource, Project, ProjectSetting
from chatbot.models import ChatConversation, ChatMessage
from progpt_backend.emails import SendUserEmailForPlans
from datetime import timedelta
from django.conf import settings
from progpt_backend.aws import S3
from cryptography.fernet import Fernet
from langchain.prompts.chat import SystemMessagePromptTemplate
from langchain.chains.question_answering.chain import load_qa_chain

# from langchain_core.documents import Document
from langchain_core.utils.html import extract_sub_links
from progpt_backend.aws_bedrock import TitanRAG

# from progpt_backend.url_scrapper import crawl
from .prompts import (
    PREFIX,
    TEMP_PREFIX,
    FORMAT_INSTRUCTIONS,
    SUFFIX,
    SMALL_TEMPLATE,
    CUSTOM_PROMPT_TEMPLATE_FOR_MEMORY,
    CUSTOM_PROMPT_TEMPLATE,
    CUSTOM_PERSONA_PROMPT_TEMPLATE,
    AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE,
    AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY,
    GRATITUDE_PROMPT_TEMPLATE,
    CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY,
    GREETINGS_PROMPT_TEMPLATE,
    MEMORY_PROMPT_TEMPLATE,
)
from langchain_aws import ChatBedrock
from langchain_anthropic import ChatAnthropic
from accounts.models import EmbeddingModelDetails, ModelDetails

from .utils import get_configured_pytesseract

# from langchain.callbacks.tracers import LangChainTracer

# tracer = LangChainTracer()

pytesseract = get_configured_pytesseract()

DATABASE_PORT = settings.DATABASE_PORT
DATABASE_PASSWORD = settings.DATABASE_PASSWORD
DATABASE_NAME_EMBEDDINGS = settings.DATABASE_NAME_EMBEDDINGS
DATABASE_USER = settings.DATABASE_USER
DATABASE_HOST = settings.DATABASE_HOST
DATABASE_NAME_HISTORY = settings.DATABASE_NAME_HISTORY
OPENAI_API_KEY = settings.OPENAI_API_KEY
LLM_SHERPA_URL = settings.LLM_SHERPA_URL
AWS_ACCESS_KEY_ID = settings.AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY = settings.AWS_SECRET_ACCESS_KEY
CONNECTION_STRING = f'postgresql://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}/{DATABASE_NAME_EMBEDDINGS}'
s3_instance = S3()
encrypt_key = settings.ENCRYPTION_KEY
cipher = Fernet(encrypt_key.encode())


conn_str_new = f'postgresql://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}/present_liked_chat'


def is_valid(url):
    parsed = urlparse(url)
    if not all([parsed.scheme, parsed.netloc]):
        return False  # Missing scheme or network location
    try:
        response = requests.head(url)  # Send a HEAD request to the URL
        # Return True if status code is 200 (OK)
        return response.status_code == 200
    except requests.exceptions.RequestException:
        return False


def is_valid_check(url):

    parsed = urlparse(url)
    return bool(parsed.netloc) and bool(parsed.scheme) and not url.lower().endswith('.pdf')


def embedding_object(model_id=None):
    if not model_id:
        # Default to Azure OpenAI if no model_id provided
        return AzureOpenAIEmbeddings(
            model="text-embedding-3-small",
            api_key=settings.AZURE_API_KEY,
            api_version="2024-08-01-preview",
            azure_endpoint=settings.AZURE_ENDPOINT,
        )

    model_type = model_id // 10

    if model_type == 1:
        return OpenAIEmbeddings(
            model="text-embedding-ada-002",
            api_key=settings.OPENAI_API_KEY,
        )
    else:
        # Model type 2 or any other defaults to Azure
        return AzureOpenAIEmbeddings(
            model="text-embedding-3-small",
            api_key=settings.AZURE_API_KEY,
            api_version="2024-08-01-preview",
            azure_endpoint=settings.AZURE_ENDPOINT,
        )


def get_all_website_links(url, internal_urls, external_urls, visited_urls):

    urls = set()
    domain_name = urlparse(url).netloc

    try:
        soup = Soup(requests.get(url).content, "html.parser")
    except requests.RequestException:
        return urls

    for a_tag in soup.findAll("a"):
        href = a_tag.attrs.get("href")
        if href == "" or href is None:
            continue

        href = urljoin(url, href)
        parsed_href = urlparse(href)
        href = parsed_href.scheme + "://" + parsed_href.netloc + parsed_href.path

        if not is_valid_check(href):
            continue

        if href in visited_urls:
            continue

        if domain_name not in href:
            external_urls.add(href)
            continue

        urls.add(href)
        internal_urls.add(href)

    return urls


def crawl(url, max_urls=10, internal_urls=None, external_urls=None, visited_urls=None, urls_visited=0):

    if internal_urls is None:
        internal_urls = set()
    if external_urls is None:
        external_urls = set()
    if visited_urls is None:
        visited_urls = set()

    if urls_visited >= max_urls:
        return internal_urls, external_urls, urls_visited

    if url in visited_urls:
        return internal_urls, external_urls, urls_visited

    urls_visited += 1
    visited_urls.add(url)

    print(f"Crawling: {url}")  # Show progress

    links = get_all_website_links(url, internal_urls, external_urls, visited_urls)

    for link in links:
        if urls_visited < max_urls:
            internal_urls, external_urls, urls_visited = crawl(link, max_urls, internal_urls, external_urls, visited_urls, urls_visited)
    print(internal_urls)
    return internal_urls, external_urls, urls_visited


# def rerank_documents(query, documents, cross_encoder):
#     # Prepare input pairs for cross-encoder
#     arr = [[query, doc.page_content] for doc in documents]

#     # Get scores from cross-encoder
#     scores = cross_encoder.predict(arr)

#     # Sort documents based on scores in descending order
#     ranked_documents = [doc for _, doc in sorted(zip(scores, documents), key=lambda x: x[0], reverse=True)]

#     return ranked_documents


def chat_object(model_id, model_instance, temperature=None):
    provider = model_instance.provider.lower()
    print(model_id)
    if provider == "openai":
        llm = ChatOpenAI(
            model_name=model_instance.model,
            api_key=settings.OPENAI_API_KEY,
            temperature=1 if model_id in [12, 13] else 0.1,
        )
    elif provider == "azure":
        llm = AzureChatOpenAI(
            model="gpt-4.1-mini",
            temperature=0,
            openai_api_key=settings.AZURE_API_KEY,
            deployment_name="gpt-4.1-mini",
            azure_endpoint=settings.AZURE_ENDPOINT,
            openai_api_version="2024-12-01-preview",
            openai_api_type='azure',
        )
    elif provider == "bedrock":
        llm = ChatBedrock(
            model_id=model_instance.model,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region=model_instance.api_version,
        )
    elif provider == "anthropic":
        llm = ChatAnthropic(model=model_instance.model, api_key=settings.ANTHROPIC_API_KEY)

    return llm


class CustomChatMessageHistory(PostgresChatMessageHistory):
    def update_session_id(self, new_session_id: str) -> None:
        """Update the session ID for the current instance and in the database"""
        update_query = f'UPDATE {self.table_name} SET session_id = %s WHERE session_id = %s;'
        self.cursor.execute(update_query, (new_session_id, self.session_id))
        self.connection.commit()
        self.session_id = new_session_id


def get_message_history_db(message_session_id, db=DATABASE_NAME_HISTORY):
    if db.lower() == DATABASE_NAME_HISTORY:
        connection_string = f'postgresql://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}/{DATABASE_NAME_HISTORY}'
        message_history = CustomChatMessageHistory(
            session_id=str(message_session_id),
            connection_string=connection_string,
        )
    return message_history


def generate_custom_prompt(query, name, collection_name, greeting_flag=False, greeting='hey'):
    check = query.lower()
    project_instance = Project.objects.get(id=collection_name)
    project_setting_inst = ProjectSetting.objects.get(project=project_instance) if project_instance is not None else None

    qa_model_id = project_setting_inst.qa_model_id
    embedding_model_id = project_setting_inst.combined_model_id

    embedding = embedding_object(embedding_model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=collection_name,
        embedding_function=embedding,
    )
    retriever = vector_store.as_retriever(search_kwargs={'k': 4})
    relevant_document = retriever.get_relevant_documents(query)
    context_text = '\n\n---\n\n'.join([doc.page_content for doc in relevant_document])

    custom_prompt_template = ''
    if greeting_flag:
        custom_prompt_template = GREETINGS_PROMPT_TEMPLATE.format(greeting=greeting.title(), name=name)

    elif not greeting_flag and project_setting_inst.custom_persona:

        if qa_model_id // 10 == 2:
            try:
                custom_prompt_template = AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE.format(
                    question=check,
                    custom_persona=project_setting_inst.custom_persona,
                    context_text=context_text,
                )
            except Exception as e:
                print(e)
        else:
            custom_prompt_template = CUSTOM_PERSONA_PROMPT_TEMPLATE.format(
                question=check,
                custom_persona=project_setting_inst.custom_persona,
                context_text=context_text,
            )
    formatted_prompt = ''
    try:
        custom_prompt = ChatPromptTemplate.from_template(custom_prompt_template)
        formatted_prompt = custom_prompt.format(context_text=context_text, check=check, question=query)
    except Exception as e:
        formatted_prompt = f"Human: \n        Query: {query}\n\n        Context: {context_text}\n\n        Persona Context: {project_setting_inst.custom_persona}\n\n        Response Guidelines:\n        - Provide a clear and helpful answer\n        - Use relevant information if available\n        -If there is no information related to the question in the context, you can simply reply with 'There is no information related to (question's topic) in the data.\n        - Be concise and informative\n        "
        # print(e)
        # print(custom_prompt_template)

    vector_store.__del__()
    del vector_store
    return formatted_prompt


def generate_prompt(not_uuid):
    project_instance = Project.objects.get(id=not_uuid)
    user_exp_obj = ProjectSetting.objects.get(project=project_instance)
    memory_key = user_exp_obj.is_memorization_enabled
    if memory_key:
        prompt_template = MEMORY_PROMPT_TEMPLATE
        input_variables = ['context', 'question', 'chat_history']
    else:
        prompt_template = SMALL_TEMPLATE
        input_variables = ['context', 'question']

    prompt = PromptTemplate(template=prompt_template, input_variables=input_variables)
    return prompt


def initialize_agent_with_tools(qa_model_id, qa_model_instance, context_text, new_project_qa, llm):
    tools = [
        Tool(
            name='Search summaries',
            func=new_project_qa.invoke,
            description='useful for answering questions. Input should be a fully formed question.',
            returnDirect=True,
        ),
        # Tool(
        #     name='llm_search',
        #     description='Search llm for recent results.',
        #     func=llm.invoke,
        # ),
        Tool(
            name='duckduckgo_search',
            func=DuckDuckGoSearchRun().invoke,
            description='Useful for searching the web for recent information. Input should be a clear search query.',
        ),
    ]
    chat_llm = chat_object(qa_model_id, qa_model_instance, temperature=0.1)
    formatted_prefix = PREFIX.format(context_text=context_text)
    formatted_temp_prefix = TEMP_PREFIX.format(context_text=context_text)
    tool_names = [tool.name for tool in tools]
    try:
        agent = initialize_agent(
            agent='zero-shot-react-description',
            tools=tools,
            llm=chat_llm,
            verbose=True,
            max_iterations=3,
            handle_parsing_errors=True,
            return_source_documents=True,
            return_intermediate_steps=True,
            early_stopping_method='generate',
            agent_kwargs={
                'prefix': formatted_prefix,
                'format_instructions': FORMAT_INSTRUCTIONS,
                'suffix': SUFFIX,
                'tool_names': tool_names,
            },
        )
    except Exception as e:
        print(e)
        try:
            agent = initialize_agent(
                agent='zero-shot-react-description',
                tools=tools,
                llm=chat_llm,
                verbose=True,
                max_iterations=3,
                handle_parsing_errors=True,
                return_source_documents=True,
                return_intermediate_steps=True,
                early_stopping_method='generate',
                agent_kwargs={
                    'prefix': formatted_temp_prefix,
                    'format_instructions': FORMAT_INSTRUCTIONS,
                    'suffix': SUFFIX,
                    'tool_names': tool_names,
                },
            )
        except Exception as e:
            print(e)

    return agent, tool_names


def add_liked_embedding(query, not_uuid, bot_message, project_instance):
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    check = query.lower()
    embedding = embedding_object(project_setting_inst.combined_model_id)
    check_embed = embedding.embed_query(check)
    Embedding_liked.objects.create(
        user_message=query,
        bot_message=bot_message,
        embedding=check_embed,
        uuid_field=not_uuid,
    )


def is_gratitude_message(query: str) -> bool:
    """Check if message is a gratitude or greeting message"""
    gratitude_phrases = {
        'thank you',
        'thanks',
        'thx',
        'thank u',
        'tysm',
        'bye',
        'goodbye',
        'see you',
        'cya',
        'good bye',
        'welcome',
        'thanks again',
        'thank you so much',
        'thank you very much',
        'thanks a lot',
        'appreciate it',
        'appreciate your help',
        'appreciate your assistance',
        'appreciate your support',
        'appreciate your time',
        'appreciate your effort',
        'appreciate your response',
        'your welcome',
        'you are welcome',
        'you are the best',
        'you are awesome',
        'you are great',
        'you are amazing',
        'you are wonderful',
        'you are fantastic',
        'you are incredible',
        'you are superb',
        'you are excellent',
        'you are perfect',
        'you are a lifesaver',
        'you saved my day',
        'you made my day',
        'you rock',
    }
    return query.lower().strip() in gratitude_phrases


def chat_langchain(new_project_qa, query, not_uuid, data):
    user_query = data.lower()
    check = query.lower()
    project_instance = Project.objects.get(id=not_uuid)
    user_exp_obj = ProjectSetting.objects.get(project=project_instance)
    # custom_persona = user_exp_obj.custom_persona

    memory_key = user_exp_obj.is_memorization_enabled
    qa_model_id = user_exp_obj.qa_model_id
    embedding_model_id = user_exp_obj.combined_model_id
    embedding = embedding_object(embedding_model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=not_uuid,
        embedding_function=embedding,
    )
    check_embed = embedding.embed_query(user_query)
    try:
        distance_output, success = search_image_embedding(check_embed, not_uuid)
        if success is True and distance_output.distance < 0.07:
            return distance_output.bot_message
    except Exception:
        pass

    cross_encoder = CrossEncoder('cross-encoder/ms-marco-TinyBERT-L-2-v2')

    gpt_key = user_exp_obj.is_gpt_response_enabled
    # docs = vector_store.similarity_search_with_score(query)
    qa_model_id = user_exp_obj.qa_model_id
    qa_model_instance = ModelDetails.objects.get(id=qa_model_id)
    if gpt_key:
        prompt = PromptTemplate.from_template('{query}')
        llm1 = chat_object(qa_model_id, qa_model_instance, temperature=0.1)

        # llm_chain = LLMChain(llm=llm1)
        retriever = vector_store.as_retriever(search_kwargs={'k': 20})
        relevant_document = retriever.get_relevant_documents(user_query)
        ranked_documents = rerank_documents(user_query, relevant_document, cross_encoder)
        top_documents = ranked_documents[:4]
        context_text = '\n\n---\n\n'.join([doc.page_content for doc in top_documents])
        agent, tools = initialize_agent_with_tools(qa_model_id, qa_model_instance, context_text, new_project_qa, llm1)

        try:
            ans = agent.invoke({'input': user_query, 'tool_names': tools})
            ans_output = ans['output']
            flag = 'true'
        except Exception as e:
            print(e)
            ans = new_project_qa.invoke(user_query)
            ans_output = ans.get('answer', ans.get('result'))
            flag = 'false'
    else:
        retriever = vector_store.as_retriever(search_kwargs={'k': 20})
        ranked_documents = []
        try:
            relevant_document = retriever.get_relevant_documents(user_query)
            ranked_documents = rerank_documents(user_query, relevant_document, cross_encoder)
        except Exception as e:
            # import traceback
            # traceback.print_exc()
            print(e)

        provider = qa_model_instance.provider.lower()
        if provider == "bedrock":
            top_documents = ranked_documents[:5]
        else:
            top_documents = ranked_documents[:10]

        context_text = '\n\n---\n\n'.join([doc.page_content for doc in top_documents])
        if memory_key:
            input_data = {
                'question': query,
            }
        else:
            input_data = {
                'context': context_text,
                'query': user_query,
            }
        if provider == "bedrock":
            aws_access_key_id = AWS_ACCESS_KEY_ID
            aws_secret_access_key = AWS_SECRET_ACCESS_KEY
            titan_rag = TitanRAG(aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key)

            ans = {}
            ans['answer'] = titan_rag.generate_response(context=context_text, query=user_query)
        else:
            try:
                ans = new_project_qa.invoke(input_data)
                # to check the logs on langsmith use below code
                # ans = new_project_qa.invoke(input_data, config={"metadata": {"project_id": str(project_instance.pk)}, "callbacks": [tracer]})
            except Exception as e:
                input_data = {'query': user_query}
                ans = new_project_qa.invoke(input_data)
        try:
            ans_output = ans['answer']
        except Exception as e:
            ans_output = ans['result']
        flag = 'false'

    page_number = []
    rows = []
    page_name = []

    if flag == 'true':
        try:
            document_agent = ans['intermediate_steps'][1][1]['source_documents']
            for doc in document_agent:
                source = doc.metadata['source']
                try:
                    data_source_id = doc.metadata['data_source_id']
                except (IndexError, KeyError, AttributeError):
                    data_source_id = ''
                source_list = [source]
                break
        except Exception as e:
            print(e)
            source_list = ['']
            data_source_id = ''
    else:
        try:
            try:
                data_source_id = ans['source_documents'][0].metadata.get('data_source_id', '')
            except (IndexError, KeyError, AttributeError):
                data_source_id = ''
            # source = docs[4].metadata.get('source', '')
            docs_answer = vector_store.similarity_search_with_relevance_scores(ans_output, score_threshold=0.8)

            try:
                file_type = docs_answer[0][0].metadata.keys()

                if 'page' in file_type:
                    # For PDF
                    page_number = set([i[0].metadata.get('page', 0) + 1 for i in docs_answer])  # Increment the page number by 1, as it is indexed starting from 0.

                elif 'row' in file_type:
                    # For CSV
                    rows = set([i[0].metadata.get('row', 0) + 2 for i in docs_answer])  # Increment the row number by 2, as it is indexed starting from 0 and also have heading row.

                elif 'page_name' in file_type:
                    # For Excel
                    page_name = list(set([i[0].metadata.get('page_name', '') for i in docs_answer]))

            except Exception as e:
                print(e)
                pass

            # source = max(docs, key=lambda x: x["score"])["metadata"].get("source", "N/A")
            max_score_document = max(docs_answer, key=lambda x: x[1])
            # source = max_score_document["metadata"]["source"]
            source = max_score_document[0].metadata.get('source', '')
            source_list = [source]
            data_source_id = max_score_document[0].metadata.get('data_source_id', '')
        except Exception:
            source_list = ['']
            data_source_id = ''

    relevant_document = source_list
    if is_gratitude_message(data):
        source = ''
        bot_ending = ''
    else:
        source = relevant_document[0] if relevant_document else ''
        bot_ending = user_exp_obj.chatbot_ending_msg or ''
    list_json = {
        'bot_message': f'{ans_output}\n\n{bot_ending}',
        'citation': source,
        'data_source_id': data_source_id,
        'page': sorted(page_number),
        'row': sorted(rows),
        'page_name': page_name,
    }

    vector_store.__del__()
    del vector_store

    return list_json


def greeting(new_project_qa, query, not_uuid):
    project_instance = Project.objects.get(id=not_uuid)
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    ans = new_project_qa.invoke(query)
    try:
        ans_output = ans['answer']
    except Exception:
        ans_output = ans['result']
    source = ''

    bot_ending = project_setting_inst.chatbot_ending_msg if project_setting_inst.chatbot_ending_msg is not None else ''
    if bot_ending != '':
        list_json = {
            'bot_message': ans_output + '\n\n',
            'citation': source,
        }
    else:
        list_json = {
            'bot_message': ans_output + str(bot_ending),
            'citation': source,
        }
    return list_json


class LinkExtractor:
    """Extract child links from a URL without reading page content."""

    def __init__(self, url: str, max_depth: int = 10, timeout: int = 10):
        self.url = url
        self.max_depth = max_depth
        self.timeout = timeout

    def get_child_links(self) -> List[str]:
        """Get child links up to max_depth without reading page content."""
        visited = set()
        return list(self._get_links_recursive(self.url, visited, 0))

    def _get_links_recursive(self, url: str, visited: Set[str], depth: int) -> Iterator[str]:
        """Recursively extract links without fetching page content."""
        if depth >= self.max_depth or url in visited:
            return
        visited.add(url)

        try:
            headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36'}

            response = requests.get(url, timeout=self.timeout, headers=headers)
            response.raise_for_status()
        except requests.RequestException as e:
            print(f'Error accessing {url}: {e}')
            return

        # Extract only links, skip content
        sub_links = extract_sub_links(response.text, url)
        for link in sub_links:
            if link not in visited:
                yield link
                yield from self._get_links_recursive(link, visited, depth + 1)


class MultiUrlRecursiveLoader(RecursiveUrlLoader):
    def __init__(
        self,
        urls: List[str],
        max_depth: Optional[int] = 2,
        use_async: Optional[bool] = None,
        extractor: Optional[Callable[[str], str]] = None,
        metadata_extractor: Optional[Callable[[str, str, requests.Response], dict]] = None,
        exclude_dirs: Optional[Sequence[str]] = (),
        timeout: Optional[int] = 10,
        prevent_outside: bool = True,
        link_regex: Union[str, re.Pattern, None] = None,
        headers: Optional[dict] = None,
        check_response_status: bool = False,
        continue_on_failure: bool = True,
        # base_url: Optional[str] = None,
        # autoset_encoding: bool = True,
        # encoding: Optional[str] = None,
    ) -> None:
        self.urls = urls
        super().__init__(
            url=urls[0],  # Pass the first URL to the parent class
            max_depth=max_depth,
            use_async=use_async,
            extractor=extractor,
            metadata_extractor=metadata_extractor,
            exclude_dirs=exclude_dirs,
            timeout=timeout,
            prevent_outside=prevent_outside,
            link_regex=link_regex,
            headers=headers,
            check_response_status=check_response_status,
            continue_on_failure=continue_on_failure,
            # base_url=base_url,
            # autoset_encoding=autoset_encoding,
            # encoding=encoding,
        )

    def lazy_load(self) -> Iterator[Document]:
        visited: Set[str] = set()
        results = []
        for url in self.urls:
            if self.use_async:
                results.extend(asyncio.run(self._async_get_child_links_recursive(url, visited)))
            else:
                results.extend(self._get_child_links_recursive(url, visited))
        return iter(results or [])


def clean_text(text: str) -> str:
    # Remove null characters and other non-printable characters
    cleaned_text = re.sub(r'[\x00-\x1F\x7F-\x9F]', '', text)
    # Replace multiple whitespace with a single space
    cleaned_text = re.sub(r'\s+', ' ', cleaned_text)
    return cleaned_text.strip()


def bs4_extractor(html: str) -> str:
    soup = Soup(html, 'lxml')
    text = soup.get_text()
    return clean_text(text)


def remove_spaces(text):
    # Remove unnecessary spaces
    cleaned_text = re.sub(r'\s+', ' ', text)
    return cleaned_text.strip()


def pdf_to_text(pdf_path):
    # Convert PDF to images
    images = convert_from_path(pdf_path)

    # Extract text from each image
    full_text = ''
    for page_num, image in enumerate(images, start=1):
        # Use Tesseract to OCR the image
        page_text = pytesseract.image_to_string(image)
        full_text += '\n-------\n' + page_text
    return full_text


def generate_embeddings(
    config: dict = None,
    urls=None,
    file_path=None,
    persist_directory=None,
    data_source=None,
    multiple=False,
    visited=False,
    project=None,
):
    encoding = tiktoken.get_encoding('cl100k_base')
    total_tokens = 0
    texts, doc_texts_counters = None, None
    image_types = ['jpeg', 'jpg', 'png', 'gif']

    project_instance = project
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    embedding_model_id = project_setting_inst.combined_model_id

    # Helper function to load and split text
    def load_and_split_documents(loader, chunk_size=None, chunk_overlap=None):
        document = loader.load()
        for doc in document:
            doc.metadata['data_source_id'] = str(data_source.id)

        text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        return text_splitter.split_documents(documents=document)

    def load_and_split_pdf(
        loader,
        chunk_size=None,
        chunk_overlap=None,
        is_ocr=None,
        text=None,
        file_name=None,
        file_path=None,
    ):
        document = []
        try:
            try:
                document = loader.load()
            except Exception as e:
                loader = PDFPlumberLoader(file_path=file_path)
                document = loader.load()
            doc_text = ''
            for doc in document:
                if doc.page_content:
                    doc.page_content = remove_spaces(doc.page_content.replace('\x00', ''))
                    doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
                    doc_text = doc_text + doc.page_content

                doc.metadata['data_source_id'] = str(data_source.id)
                doc.metadata['source'] = file_name
            differ = difflib.Differ()
            diff = list(differ.compare(text, doc_text))
            words1 = text.split()
            words2 = doc_text.split()
            diff = list(difflib.ndiff(words1, words2))
            changes = [word[2:] for word in diff if word[0] in ('+', '-')]
            joined_phrase = ' '.join(changes)
            to_append_doc = Document(
                page_content=joined_phrase,
                metadata={
                    'data_source_id': str(data_source.id),
                    'content_type': 'diff',
                    'source': file_name,
                },
            )
            document.append(to_append_doc)

        except Exception as e:
            print(f'An error occurred: {e}')

        text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        return text_splitter.split_documents(documents=document)

    def load_and_split_urls(loader, chunk_size=None, chunk_overlap=None, url=None):
        document = []
        try:
            document = loader.load()
            for doc in document:
                if doc.page_content:
                    # Clean up page content
                    doc.page_content = remove_spaces(doc.page_content.replace('\x00', ''))  # Remove null characters
                    doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
                doc.metadata['data_source_id'] = str(data_source.id)
                doc.metadata['source'] = str(url)

        except Exception as e:
            print(f'An error occurred: {e}')

        text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        return text_splitter.split_documents(documents=document)

    # Helper function for tokenizing and counting tokens

    def tokenize_and_count(texts):
        total_tokens_local = 0
        for text_chunk in texts:
            if isinstance(text_chunk, str):
                tokens = encoding.encode(text_chunk)
                total_tokens_local += len(tokens)
        return total_tokens_local

    def split_pdf(input_pdf_path, output_folder, pages_per_chunk=5):
        # Ensure the output folder exists
        os.makedirs(output_folder, exist_ok=True)

        # Get the total number of pages in the PDF
        result = subprocess.run(['pdfinfo', input_pdf_path], stdout=subprocess.PIPE, text=True)
        num_pages = int([line for line in result.stdout.splitlines() if 'Pages:' in line][0].split(':')[1].strip())

        # Split the PDF into chunks of pages_per_chunk pages
        for start_page in range(1, num_pages + 1, pages_per_chunk):
            end_page = min(start_page + pages_per_chunk - 1, num_pages)
            output_path = os.path.join(output_folder, f'pages_{start_page}_to_{end_page}.pdf')
            subprocess.run(['pdftk', input_pdf_path, 'cat', f'{start_page}-{end_page}', 'output', output_path])

    # Processing documnets
    if file_path:
        print(os.path.exists(file_path))
        _, file_extension = os.path.splitext(file_path)
        file_name = file_path.split('/')[-1]
        file_extension = file_extension.lower()
        final_path = '/'.join(file_path.split('/')[:-1])
        output_path = os.path.join(final_path, str(data_source.id))

        if file_extension == '.pdf':
            os.makedirs(output_path, exist_ok=True)
            print(os.path.exists(output_path))
            print(os.getcwd())
            reader = PdfReader(file_path)
            total_pages = len(reader.pages)
            all_texts = []

            # Prepare counters
            start_page = 0
            chunk_index = 1
            chunk_size = settings.FILE_CRAWLER_CHUNK_SIZE
            percentage_crawled = 0
            while start_page < total_pages:
                try:
                    # end_page is exclusive, so pages [start_page..end_page-1]
                    end_page = min(start_page + chunk_size, total_pages)
                    # -------------------------
                    # 1. Extract the chunk
                    # -------------------------
                    writer = PdfWriter()
                    for page_num in range(start_page, end_page):
                        writer.add_page(reader.pages[page_num])

                    chunk_filename = os.path.join(output_path, f"chunk-[{start_page}-{end_page}]-{total_pages}.pdf")
                    with open(chunk_filename, "wb") as chunk_file:
                        writer.write(chunk_file)

                    text = pdf_to_text(chunk_filename)

                    loader = LLMSherpaFileLoader(
                        file_path=chunk_file,
                        new_indent_parser=True,
                        apply_ocr=False,
                        strategy='chunks',
                        llmsherpa_api_url=LLM_SHERPA_URL + '/api/parseDocument?renderFormat=all&applyOcr=yes',
                    )
                    is_ocr = True
                    texts = load_and_split_pdf(
                        loader,
                        chunk_size=2000,
                        chunk_overlap=100,
                        is_ocr=is_ocr,
                        text=text,
                        file_name=file_name,
                        file_path=file_path,
                    )
                    # -------------------------
                    # 3. Delete the chunk file
                    # -------------------------
                    os.remove(chunk_filename)
                    all_texts.extend(texts)
                    percentage_crawled = round(end_page * 100 / total_pages, 1)
                    print(f'{percentage_crawled}% of {file_name} is crawled.')

                    # Advance for the next iteration
                    start_page = end_page
                    chunk_index += 1
                except Exception as e:
                    chunk_index = chunk_index
                    continue
            print("All chunks processed. The original PDF remains unchanged.")
            texts = all_texts
            os.removedirs(output_path)

        elif file_extension == '.csv':
            loader = CSVLoader(file_path, encoding='utf-8', csv_args={'delimiter': ','})
            texts = load_and_split_documents(loader, chunk_size=2000, chunk_overlap=100)

        elif file_path.lower().endswith('.xlsx') or file_path.lower().endswith('.xls'):
            loader = UnstructuredExcelLoader(file_path, mode='elements')
            texts = loader.load()
            for doc in texts:
                if doc.page_content:
                    # Clean up page content
                    doc.page_content = remove_spaces(doc.page_content.replace('\x00', ''))  # Remove null characters
                    doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
                doc.metadata['data_source_id'] = str(data_source.id)

        elif file_extension in ['.docx', '.doc']:
            texts = load_and_split_documents(Docx2txtLoader(file_path), chunk_size=2000, chunk_overlap=100)

        elif file_extension in ['.ppt', '.pptx']:
            texts = load_and_split_documents(UnstructuredPowerPointLoader(file_path), chunk_size=3000, chunk_overlap=100)

        elif any(file_path.lower().endswith(f'.{img_type}') for img_type in image_types):
            texts = load_and_split_documents(UnstructuredImageLoader(file_path), chunk_size=3000, chunk_overlap=100)
        elif file_extension == '.txt':
            texts = load_and_split_documents(TextLoader(file_path), chunk_size=2000, chunk_overlap=100)

        doc_texts_counters = texts

    # Process by config (Confluence)
    elif config is not None:
        confluence_url = config.get('confluence_url')
        username = config.get('username')
        api_key = config.get('api_key')
        space_key = list(config.get('space_key', []))
        documents, embedding = [], embedding_object(embedding_model_id)
        loader = ConfluenceLoader(url=confluence_url, username=username, api_key=api_key)
        for space_key in space_key:
            try:
                if space_key[1] is True:
                    documents.extend(loader.load(space_key=space_key[0], include_attachments=True, limit=100))
                    for doc in documents:
                        doc.metadata['data_source_id'] = str(data_source.id)

                    text_splitter = CharacterTextSplitter(chunk_size=6000, chunk_overlap=50)
                else:
                    documents.extend(loader.load(space_key=space_key[0], limit=100))
                    for doc in documents:
                        doc.metadata['data_source_id'] = str(data_source.id)
                    text_splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=50)

                # Perform further token-based splitting
                texts = text_splitter.split_documents(documents)
                token_splitter = TokenTextSplitter(chunk_size=1000, chunk_overlap=10, encoding_name='cl100k_base')
                texts = token_splitter.split_documents(texts)
                doc_texts_counters = texts

            except Exception as e:
                logging.exception(f'Confluence load error: {e}')
                raise ValueError(e)
    elif urls:
        # if not visited:
        # crawler = WebCrawler()
        # crawler.warmup()
        crawler = []
        all_urls = [url['url'] for url in urls if url.get('key') == 'True']
        all_urls.extend([url['url'] for url in urls if url.get('key') == 'False'])
        sub_url_key = urls[0].get('key')

        if sub_url_key == 'True':
            multiple = True

        text_data = crawler.run(url=all_urls[0], only_text=True)
        if text_data.success is False:
            text_data = crawler.run(url=all_urls[0], only_text=True)

        if sub_url_key == 'False' and text_data.success is False and multiple is True:
            raise ValueError("Invalid source_type. Supported values are 'pdf', 'confluence', 'url'.")

        if multiple and not visited:
            total_urls_visited = 0
            internal_urls = set()
            external_urls = set()
            visited = True
            internal_urls, external_urls, total_urls_visited = crawl(all_urls[0], max_urls=100)
            all_links = internal_urls
            all_links = list(internal_urls)
        if multiple:
            for i in all_links:

                generate_embeddings(
                    data_source=data_source,
                    urls=[{'url': i, 'key': 'False'}],
                    persist_directory=persist_directory,
                    multiple=False,
                    visited=visited,
                    project=project,
                )

        text_data = str(text_data.cleaned_html)
        if len(text_data) > 10000:
            time.sleep(30)
        print(len(text_data))

        with tempfile.NamedTemporaryFile(delete=True, mode='w+', suffix='.txt') as temp_file:
            temp_file.write(text_data)
            temp_file.flush()
            loader = TextLoader(temp_file.name)

            texts = load_and_split_urls(loader, chunk_size=3000, chunk_overlap=50, url=all_urls[0])
            doc_texts_counters = texts

    else:
        raise ValueError("Invalid source_type. Supported values are 'pdf', 'confluence', 'url'.")

    if texts:
        total_tokens = tokenize_and_count([doc.page_content for doc in doc_texts_counters])

        embedding = embedding_object(embedding_model_id)

        try:
            vector_store = PGVector.from_texts(
                embedding=embedding,
                texts=texts,
                collection_name=persist_directory,
                connection_string=CONNECTION_STRING,
            )

        except Exception:
            vector_store = PGVector.from_documents(
                embedding=embedding,
                documents=texts,
                collection_name=persist_directory,
                connection_string=CONNECTION_STRING,
            )
        vector_store.__del__()
        del vector_store
        file_crawl_status, file_index_status = True, True

    else:
        file_crawl_status, file_index_status = False, False
    words_used = total_tokens * (4 / 3)
    return file_crawl_status, file_index_status, words_used


def database_generate_embedding(
    config: dict = None,
    urls=None,
    file_path=None,
    persist_directory=None,
    data_source=None,
    multiple=False,
    visited=False,
    project=None,
    db_instance=None,
):
    encoding = tiktoken.get_encoding('cl100k_base')
    total_tokens = 0
    texts = None

    # Handle embedding model setup (same as before)
    project_instance = project
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    embedding_model_id = project_setting_inst.combined_model_id

    # Utility function for tokenizing and counting tokens
    def tokenize_and_count(texts):
        total_tokens_local = 0
        for text_chunk in texts:
            if isinstance(text_chunk, str):
                tokens = encoding.encode(text_chunk)
                total_tokens_local += len(tokens)
        return total_tokens_local

    # Handle input source: File, URL, or Database
    if db_instance:
        if db_instance.db_type == 'mysql':
            db_uri = f'mysql+mysqlconnector://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        elif db_instance.db_type == 'postgres':
            db_uri = f'postgresql://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        elif db_instance.db_type == 'mssql':
            db_uri = f'mssql+pymssql://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        else:
            raise ValueError('Unsupported database dialect.')

        # Extract text from the database
        db = SQLDatabase.from_uri(db_uri)
        text_data = db.get_table_info()
        if text_data:
            text_splitter = RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=100)
            texts = text_splitter.split_text(text_data)
    else:
        raise ValueError('Invalid source_type.')

    # Generate embeddings
    if texts:
        total_tokens = tokenize_and_count(texts) if texts else 0

        try:
            print('Entered database generate embeddings function......./////////')
            embeddings = embedding_object(embedding_model_id)

            # Store embeddings in PGVector
            vector_store = PGVector.from_texts(
                connection_string=CONNECTION_STRING,
                collection_name=persist_directory,
                embedding=embeddings,
                texts=texts,
            )

            vector_store.__del__()
            del vector_store
            file_crawl_status, file_index_status = True, True

        except Exception as e:
            print(f'Error occurred during embedding generation: {e}')
            file_crawl_status, file_index_status = False, False
    else:
        file_crawl_status, file_index_status = False, False

    words_used = total_tokens * (4 / 3)
    return file_crawl_status, file_index_status, words_used


def get_response_from_db(query, data_source_id, conversation_id, project_id=None):
    try:

        not_uuid = project_id
        project_setting_inst = ProjectSetting.objects.get(project__id=project_id)
        embedding_model_id = project_setting_inst.combined_model_id
        embedding = embedding_object(embedding_model_id)
        vector_store = PGVector(
            connection_string=CONNECTION_STRING,
            collection_name=not_uuid,
            embedding_function=embedding,
        )
        check_embed = embedding.embed_query(query)
        try:
            distance_output, success = search_image_embedding(check_embed, not_uuid)
            if success is True and distance_output.distance < 0.06:
                return distance_output.bot_message
        except Exception:
            pass
        bot_response = 'Something went wrong. Please try again'
        sql_query, is_csv, csv_path = '', False, ''
        try:
            bot_response, sql_query, is_csv, csv_path = get_query_response(query, data_source_id, conversation_id, project_id)
        except Exception as e:
            print(e)
            bot_response = 'Please rephrase your query and try again'
        try:
            response = generate_graph(bot_response)
            image_path = create_bar_graph(response, project_id)
            is_graph = True
        except Exception as e:
            is_graph = False
            response = ''

        # conversation = ChatConversation.objects.get(id=conversation_id)
        # db_info = ChatMessage(
        #     conversation=conversation,
        #     user_message=query,
        #     bot_message=bot_response,
        #     created_at=timezone.now(),
        # )
        # db_info.save()
        result = {
            'bot_message': bot_response,
            'is_graph': is_graph,
            'sql_query': sql_query,
            'csv_url': csv_path,
            'is_csv': is_csv,
        }
        # If there is a graph, include the image URL and graph data
        if is_graph:
            result.update({'image_url': image_path, 'graph_data': response})
        return result  # Return the response as a dictionary

    except Exception as e:
        # Handle unexpected errors
        print(e)
        return {'status': 'error', 'message': f'An unexpected error occurred: {str(e)}'}


def get_query_response(user_query: str, data_source_id: int, conversation_id: int, project_id):
    db_instance = DataSource.objects.get(id=data_source_id)
    memory_instance = ProjectSetting.objects.get(project__id=project_id)
    if conversation_id and memory_instance.is_memorization_enabled:
        chat_history = [
            {
                'id': chat_message.id,
                'conversation_id': chat_message.conversation.id,
                'user_query': chat_message.user_message,
                'bot_response': chat_message.bot_message,
            }
            for chat_message in ChatMessage.objects.filter(conversation__id=conversation_id).order_by('created_at')
        ]
    else:
        chat_history = []
    context = get_embeddings(db_instance, user_query, project_id)
    if db_instance:
        db_uri = None
        if db_instance.db_type == 'mysql':
            db_uri = f'mysql+mysqlconnector://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        elif db_instance.db_type == 'postgres':
            db_uri = f'postgresql://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        elif db_instance.db_type == 'mssql':
            db_uri = f'mssql+pymssql://{db_instance.db_username}:{cipher.decrypt(db_instance.db_password.encode()).decode()}@{db_instance.db_host}:{db_instance.db_port}/{db_instance.name}'
        if db_uri:
            db = SQLDatabase.from_uri(db_uri)
            response, sqlResponse = get_response(user_query, db, chat_history, context)
            try:
                sql_response = db._execute(sqlResponse)
                df = pd.DataFrame(sql_response)
                csv_path = 'csv/' + str(uuid.uuid4()) + '.csv'
                csv_buffer = io.BytesIO()
                df.to_csv(csv_buffer, index=False)
                csv_buffer.seek(0)
                file_name = f'{project_id}/{str(uuid.uuid4())}.csv'
                s3_instance.post(file_name, csv_buffer, 'projects', False)

                is_csv = True
            except Exception as e:
                print(f'Error saving CSV: {e}')
                file_name = ''
                is_csv = False
            return response, sqlResponse, is_csv, file_name
        return 'Unsupported database dialect'
    return "Can't connect to the database"


def get_embeddings(db_instance, user_query, project_id=None):
    try:
        project_instance = Project.objects.get(id=project_id)
        project_setting_inst = ProjectSetting.objects.get(project=project_instance)
        embedding_model_id = project_setting_inst.combined_model_id
        embeddings = embedding_object(embedding_model_id)
        vector_store = PGVector(
            connection_string=CONNECTION_STRING,
            collection_name=str(project_instance.id),
            embedding_function=embeddings,
        )
        retriever = vector_store.as_retriever(search_kwargs={'k': 8})
        result = retriever.get_relevant_documents(user_query)
        return result
    except Exception as e:
        print('Error:-', e)


def get_response(user_query: str, db: SQLDatabase, chat_history: list, context):
    sql_chain = get_sql_chain(db, context)
    template = """
    You are a data analyst at a company. You are interacting with a user who is asking you questions about the company's database.
    Based on the table schema below, question, sql query, and sql response, write a natural language response with beautification also highlight the bold and italic if needed.
    <SCHEMA>{schema}</SCHEMA>

    Conversation History: {chat_history}
    SQL Query: <SQL>{query}</SQL>
    User question: {question}
    SQL Response: {response}"""

    prompt = ChatPromptTemplate.from_template(template)
    llm = AzureChatOpenAI(
        model_name='gpt-4',
        deployment_name='gpt-4o',
        azure_endpoint=settings.AZURE_ENDPOINT,
        openai_api_version='2024-08-01-preview',
        openai_api_key=settings.AZURE_API_KEY,
        openai_api_type='azure',
        temperature=0.1,
    )
    generated_sql_query = []

    chain = (
        RunnablePassthrough.assign(query=sql_chain).assign(schema=lambda _: db.get_table_info(), response=lambda vars: db.run(vars['query']))
        | (
            lambda vars: (
                generated_sql_query.append(vars['query']),
                print(f"Generated SQL Query: {vars['query']}\n"),
                vars,
            )[2]
        )
        | prompt
        | llm
        | StrOutputParser()
    )

    try:
        resp = chain.invoke({'question': user_query, 'chat_history': chat_history})
    except Exception as e:
        print('Error :', e)
    return resp, generated_sql_query[0]


def get_sql_chain(db: SQLDatabase, context):
    template = """
    You are a data analyst at a company. You are interacting with a user who is asking you questions about the company's database.
    Based on the table schema below, write a SQL query that would answer the user's question. Take the conversation history into account.

    <SCHEMA context>{schema}</SCHEMA context>

    Conversation History: {chat_history}
    Generate SQL query in such a way that, maximum information can be extracted. For example- if your are using count and if groupby can be applied that use it.
    Write only the SQL query and nothing else. Do not wrap the SQL query in any other text, not even backticks.
    If there may be multiple values can be genearated from query then change SQL query accordingly as given in below examples.
    generate answer like below examples. You can use any function in SQL i.e. GROUP BY, WHERE , HAVING
    For example:
    Question: which 3 artists have the most tracks?
    SQL Query: SELECT ArtistId, COUNT(*) as track_count FROM Track GROUP BY ArtistId ORDER BY track_count DESC LIMIT 3;
    Question: Name 10 artists
    SQL Query: SELECT Name FROM Artist LIMIT 10;

    Your turn:

    Question: {question}
    SQL Query:
    """

    prompt = ChatPromptTemplate.from_template(template)
    try:
        llm = AzureChatOpenAI(
            model_name='gpt-4o',
            deployment_name='gpt-4o',
            azure_endpoint=settings.AZURE_ENDPOINT,
            openai_api_version='2024-08-01-preview',
            openai_api_key=settings.AZURE_API_KEY,
            openai_api_type='azure',
        )
    except Exception as e:
        print('Error:- ', e)

    def get_schema(_):
        return context

    return RunnablePassthrough.assign(schema=get_schema) | prompt | llm | StrOutputParser()


def generate_graph(data_input: str):
    """
    This function takes a data input string, sends it to GPT-4 for analysis,
    and generates a bar graph if applicable. If no graph can be generated,
    it returns a message indicating that.

    :param data_input: A string containing the data to analyze.
    :return: None
    """
    # Define the prompt template
    prompt_template = PromptTemplate(
        input_variables=['data'],
        template=(
            'Given the following data:\n\n{data}\n\n'
            'if you dont have proper data and values for x and y coordinates for graph , dont create data by yourself'
            'Determine if a sensefull bar graph can be created not unecessary. If yes, provide the bar graph values in JSON format. '
            "If not, return 'No graph available for this.'\n\n"
            "Make sure to strictly return json respose nothing else. It should contain 'xlabel', 'ylabel', 'graph_title', 'keys', and 'values'  strictly"
        ),
    )

    # Initialize the LLMChain with the GPT-4 model
    llm = AzureChatOpenAI(
        model_name='gpt-4o',
        deployment_name='gpt-4o',
        azure_endpoint=settings.AZURE_ENDPOINT,
        openai_api_version='2024-08-01-preview',
        openai_api_key=settings.AZURE_API_KEY,
        openai_api_type='azure',
    )
    chain = LLMChain(llm=llm, prompt=prompt_template)
    # Run the chain with the input data
    response = chain.run({'data': data_input})
    json_part = re.search(r'\{[\s\S]*\}', response).group()
    json_data = json.loads(json_part)
    return json_data


def create_bar_graph(graph_data: dict, project_id):
    """
    This function takes a dictionary of graph data and generates a bar graph.

    :param graph_data: A dictionary where keys are labels and values are the corresponding values.
    :return: None
    """
    plt.switch_backend('Agg')
    plt.figure(figsize=(10, 5))
    plt.bar(graph_data['keys'], graph_data['values'], color='blue')
    plt.xlabel(graph_data['xlabel'])
    plt.ylabel(graph_data['ylabel'])
    plt.title(graph_data['graph_title'])
    plot_buffer = io.BytesIO()
    plt.savefig(plot_buffer, format='png')
    plot_buffer.seek(0)
    file_name = f'{project_id}/{str(uuid.uuid4())}.png'
    s3_instance.post(file_name, plot_buffer, 'projects', False)
    return file_name


def retrieval_qa_chain(chat_history_session, prompt=None, project_id=None):
    project_instance = Project.objects.get(id=project_id)
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    custom_persona = project_setting_inst.custom_persona
    memory_key = project_setting_inst.is_memorization_enabled

    qa_model_id = project_setting_inst.qa_model_id
    qa_model_instance = ModelDetails.objects.get(id=qa_model_id)
    embedding_model_id = project_setting_inst.combined_model_id
    embedding = embedding_object(embedding_model_id)

    llm = chat_object(qa_model_id, qa_model_instance, temperature=0)
    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=project_id,
        embedding_function=embedding,
    )
    retriever = vector_store.as_retriever(search_kwargs={'k': 5})
    message_history = get_message_history_db(chat_history_session, DATABASE_NAME_HISTORY)

    if custom_persona:
        memory = ConversationBufferMemory(
            memory_key='chat_history',
            return_messages=True,
            chat_memory=message_history,
            output_key='result',
        )
        if not memory_key:
            memory.clear()
        chain = RetrievalQA.from_chain_type(
            llm=llm,
            retriever=retriever,
            return_source_documents=True,
            memory=memory if memory_key else None,
        )
    else:
        # memory = ConversationBufferMemory(
        #     memory_key='chat_history',
        #     return_messages=True,
        #     chat_memory=message_history,
        #     output_key='answer',
        # )
        # if not memory_key:
        #     memory.clear()
        if memory_key:
            memory = ConversationBufferMemory(
                memory_key='chat_history',
                return_messages=True,
                chat_memory=message_history,
                output_key='answer',
            )
            chain = ConversationalRetrievalChain.from_llm(
                llm=llm,
                retriever=retriever,
                return_source_documents=True,
                memory=memory,
                combine_docs_chain_kwargs={'prompt': prompt},
                rephrase_question=False,
            )
        else:
            chain = RetrievalQA.from_llm(
                llm=llm,
                return_source_documents=True,
                retriever=retriever,
                prompt=prompt,
            )

    vector_store.__del__()
    del vector_store
    return chain


def delete_projects(COLLECTION_NAME):
    project_instance = Project.objects.get(id=COLLECTION_NAME)
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    embedding_model_id = project_setting_inst.combined_model_id
    embedding = embedding_object(embedding_model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=str(COLLECTION_NAME),
        embedding_function=embedding,
    )
    vector_store.delete_collection()

    vector_store.__del__()
    del vector_store


def add_new_data(data, not_uuid):
    project_instance = Project.objects.get(id=not_uuid)
    project_setting_inst = ProjectSetting.objects.get(project=project_instance)
    embedding_model_id = project_setting_inst.combined_model_id
    embedding = embedding_object(embedding_model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=not_uuid,
        embedding_function=embedding,
    )
    text_embedding = embedding.embed_query(data)
    source_document = vector_store.similarity_search_with_relevance_scores(data)
    source = source_document[0]
    conn = psycopg2.connect(CONNECTION_STRING)
    cursor = conn.cursor()
    cursor.execute('SELECT uuid FROM langchain_pg_collection WHERE name = %s', (not_uuid,))
    document_id = cursor.fetchone()[0]

    cursor.execute('SELECT embedding FROM langchain_pg_embedding WHERE collection_id = %s', (document_id,))
    existing_embedding = cursor.fetchall()
    cursor.execute('SELECT cmetadata FROM langchain_pg_embedding WHERE collection_id = %s', (document_id,))
    data_source_citation = cursor.fetchone()
    citation = source[0].metadata.get('source')
    data_source_id = source[0].metadata.get('data_source_id')
    # loader = TextLoader(data)
    embeddings_array = np.array([embedding[0] for embedding in existing_embedding])
    metadata = {'source': citation, 'data_source_id': data_source_id}
    document = Document(page_content=data, metadata=metadata)
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=100)
    texts = text_splitter.split_documents(documents=[document])
    # add_embedding=[]
    # for chunk in texts:
    #     text_content = chunk.page_content
    #     response = openai.Embedding.create(
    #     input=text_content,
    #     model="text-embedding-ada-002"
    # )
    #     embedding = {
    #     "embedding": response['data'][0]['embedding'],
    #     "metadata": chunk.metadata
    # }
    # add_embedding.append(embedding)
    # print(add_embedding)
    # new_embedding = np.array(new_embedding)
    # openai.Embedding.create(
    # input=text,
    # model="text-embedding-ada-002"  # Model used for generating embeddings
    # )
    try:
        try:
            PGVector.from_texts(
                embedding=embedding,
                texts=texts,
                collection_name=not_uuid,
                connection_string=CONNECTION_STRING,
            )
        except Exception as e:
            PGVector.from_documents(
                embedding=embedding,
                documents=texts,
                collection_name=not_uuid,
                connection_string=CONNECTION_STRING,
            )
    except Exception as e:
        print(e)
    cursor.close()
    conn.close()

    vector_store.__del__()
    del vector_store
    return True


# def delete_embeddings(file_path, collection_name, data_id=None):
#     try:
#         data_instance = DataSource.objects.get(id=data_id)

#         base_query = f"""
#         DELETE FROM langchain_pg_embedding
#         WHERE collection_id = (
#             SELECT uuid FROM langchain_pg_collection
#             WHERE name = '{collection_name}'
#         )
#         """

#         if data_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
#             condition = f"AND cmetadata->>'source' = '{file_path}'"

#         elif data_instance.type == DataSource.WebURL:
#             if data_instance.is_fetch_attachments_enabled:
#                 condition = f"AND cmetadata->>'source' LIKE '{file_path}%'"
#             else:
#                 condition = f"AND cmetadata->>'source' = '{file_path}'"

#         elif data_instance.type == DataSource.Confluence:
#             space_key = data_instance.name
#             file_path = f'{file_path}/spaces/{space_key}'
#             condition = f"AND cmetadata->>'source' LIKE '{file_path}%'"

#         sql_query = base_query + condition

#         with psycopg2.connect(
#             host=DATABASE_HOST,
#             user=DATABASE_USER,
#             password=DATABASE_PASSWORD,
#             database=DATABASE_NAME_EMBEDDINGS,
#             port=DATABASE_PORT,
#         ) as conn:
#             with conn.cursor() as cur:
#                 cur.execute(sql_query)
#                 conn.commit()
#         conn.close()
#         print('Embeddings deleted successfully')

#     except Exception as e:
#         print(str(e), '----')


def search_image_embedding(embedding, uuid_field):
    success = False
    get_embeddings = Embedding_liked.objects.filter(uuid_field=uuid_field)
    try:
        find_distance = get_embeddings.annotate(distance=CosineDistance("embedding", embedding)).order_by("distance")[0]
        success = True
    except Exception:
        success = False
        find_distance = 0
    return find_distance, success


# @csrf_exempt
# def send_emails():
#     print('===================================Schedular for reminding plan expiry============================')
#     today = timezone.localtime()
#     two_days_before_expiry = today + timedelta(days=2)
#     one_day_after_expiry = today - timedelta(days=1)
#     users_to_notify_before_expiry = SignUp.objects.filter(
#         subscription=True
#     )

#     for user in users_to_notify_before_expiry:
#         expiryDate = user.plan_expiry.date()
#         subscription_name = user.subs_name
#         if(expiryDate == two_days_before_expiry.date() and subscription_name != 'free' and user.cancel_at_end == False):
#             SendUserEmailForPlans(
#                 template_name='Reminder_emails.html',
#                 mail_subject='Your plan is going to renew soon!',
#                 to_email=user.email,
#                 email_type='ExpiryWarning',
#                 username=user.username,
#                 description={
#                     'heading':'Your plan is going to renew soon!',
#                     'plan_name':f'Just a quick reminder that your plan will renew in 2 days, on {user.plan_expiry.date()}.',
#                     'para':'To keep enjoying our services without interruption, please maintain a sufficient balance in your account or consider updating to one of our plans. We offer more features, better flexibility, and priority support.' }
#             )
#             print(f'{today} -> Mail Has been sent to: {user.email}')

#         elif(expiryDate == one_day_after_expiry.date() and subscription_name == 'free'):
#             SendUserEmailForPlans(
#                 template_name='Reminder_emails.html',
#                 mail_subject='Your free plan has been expired! Upgrade now.',
#                 to_email=user.email,
#                 email_type='ExpiryNotice',
#                 username=user.username,
#                 description={
#                     'heading':'Your free plan has been expired! Upgrade now.',
#                     'plan_name':f'Just a quick reminder that your free plan has been expired on {user.plan_expiry.date()}.',
#                     'para':'To keep enjoying our services, Please update to our plans (Standard, Premium, Enterprise). We offer more features, better flexibility, and priority support.' }
#             )
#             print(f'{today} -> Mail has been sent to: {user.email}')

#         elif(expiryDate == two_days_before_expiry.date() and subscription_name == 'free'):
#             SendUserEmailForPlans(
#                 template_name='Reminder_emails.html',
#                 mail_subject='Your free plan is going to expire soon! Upgrade now.',
#                 to_email=user.email,
#                 email_type='ExpiryNotice',
#                 username=user.username,
#                 description={
#                     'heading':'Your free plan is going to expire soon! Upgrade now.',
#                     'plan_name':f'Just a quick reminder that your free plan will expire in 2 days, on {user.plan_expiry.date()}.',
#                     'para':'To keep enjoying our services without interruption, please consider updating to one of our plans. We offer more features, better flexibility, and priority support.' }
#             )
#             print(f'{today} -> Mail Has been sent to : {user.email}')


#         else:
#             print(f'{today} -> No mail has been sent to : {user.email}')
GLOBAL_CROSS_ENCODER = None


def get_cross_encoder():
    """Returns global cross-encoder instance, initializing if needed"""
    global GLOBAL_CROSS_ENCODER
    if GLOBAL_CROSS_ENCODER is None:
        GLOBAL_CROSS_ENCODER = CrossEncoder('cross-encoder/ms-marco-TinyBERT-L-2-v2')
    return GLOBAL_CROSS_ENCODER


def get_retriever(project_id, embedding, k=20):
    """Creates a vector store retriever."""
    return PGVector(connection_string=CONNECTION_STRING, collection_name=project_id, embedding_function=embedding).as_retriever(search_kwargs={'k': k})


def rerank_documents(query, documents, cross_encoder, return_scores=False):
    """
    Reranks documents based on their relevance to the query using a cross-encoder.
    """
    arr = [[query, doc.page_content] for doc in documents]
    if len(arr) == 0:
        if return_scores:
            return [], []
        return []
    scores = cross_encoder.predict(arr)

    # Create sorted list of (document, score) tuples
    scored_docs = sorted(zip(documents, scores), key=lambda x: x[1], reverse=True)

    if return_scores:
        ranked_documents = [doc for doc, _ in scored_docs]
        scores_list = [score for _, score in scored_docs]
        return ranked_documents, scores_list
    else:
        return [doc for doc, _ in scored_docs]


def retrieve_and_rank(query, project_id, embedding, k=20):
    """Performs retrieval and re-ranking using global cross-encoder"""
    cross_encoder = get_cross_encoder()
    retriever = get_retriever(project_id, embedding, k)
    relevant_docs = retriever.get_relevant_documents(query)
    return rerank_documents(query, relevant_docs, cross_encoder, return_scores=True)


def generate_prompt_template_string(settings):
    """Selects the correct prompt template string based on project settings."""
    # Corrected syntax for the if statement
    if settings.qa_model_id // 10 == 2:  # Azure models
        return AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY
    return CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY


def format_query_response(response_text, ranked_docs=None, confidence_threshold=-3):
    source_list, page_numbers, rows, page_names, scores = [], set(), set(), set(), []
    data_source_id = ''

    if ranked_docs:
        for doc in ranked_docs:
            score = doc.metadata.get('score', None)
            if score is not None and score >= confidence_threshold:
                scores.append(score)
                source_list.append(doc.metadata.get('source', ''))
                if 'page_number' in doc.metadata:
                    page_numbers.add(doc.metadata.get('page_number', 0) + 1)
                if 'row' in doc.metadata:
                    rows.add(doc.metadata.get('row', 0) + 2)
                if 'page_name' in doc.metadata:
                    page_names.add(doc.metadata.get('page_name', ''))
                if not data_source_id:
                    data_source_id = doc.metadata.get('data_source_id', '')

    return {
        'bot_message': response_text,
        'citation': source_list[0] if source_list else '',
        'data_source_id': data_source_id,
        'page': sorted(page_numbers),
        'row': sorted(rows),
        'page_name': list(page_names),
        'all_sources': source_list,
        'scores': scores,
    }


def format_response(response_text, settings, query, scored_docs, scores=None, confidence_threshold=-3):
    """
    Formats final response with citations filtered by confidence threshold.
    Only includes documents with relevance score >= confidence_threshold.
    """
    source_list, page_numbers, rows, page_names = [], set(), set(), set()
    data_source_id = ''

    # Filter documents by confidence threshold
    filtered_docs = [(doc, score) for doc, score in zip(scored_docs, scores) if score >= confidence_threshold]

    if filtered_docs:
        for doc, score in filtered_docs:
            source_list.append(doc.metadata.get('source', ''))
            if 'page_number' in doc.metadata:
                page_numbers.add(doc.metadata.get('page_number', 0) + 1)
            if 'row' in doc.metadata:
                rows.add(doc.metadata.get('row', 0) + 2)
            if 'page_name' in doc.metadata:
                page_names.add(doc.metadata.get('page_name', ''))
            if not data_source_id:  # Take first valid data source ID
                data_source_id = doc.metadata.get('data_source_id', '')

    # Handle chatbot ending message
    bot_ending = '' if is_gratitude_message(query) else settings.chatbot_ending_msg or ''

    return {
        'bot_message': f'{response_text}\n\n{bot_ending}'.strip(),
        'citation': source_list[0] if source_list else '',
        'data_source_id': data_source_id,
        'page': sorted(page_numbers),
        'row': sorted(rows),
        'page_name': list(page_names),
        # Include all sources for debugging/analytics
        'all_sources': source_list,
        # Include confidence scores for analysis
        'scores': [score for _, score in filtered_docs],
    }


msg_greetings = {'hi', 'hello', 'hey', 'hola', 'good morning', 'good evening'}


def handle_query(query, name, project_id, chat_history_session, conversation_id=None, chat_history_limit=3):
    """
    Handles the entire query process with an efficient, non-redundant workflow.
    Chain creation and chat history management are now handled directly within this function.
    """
    try:
        project = Project.objects.get(id=project_id)
        settings = ProjectSetting.objects.get(project=project)
        embedding = embedding_object(settings.combined_model_id)
        llm = chat_object(settings.qa_model_id, ModelDetails.objects.get(id=settings.qa_model_id), temperature=0.1 if settings.is_gpt_response_enabled else 0)

        # --- 1. Handle Greetings & Special Cases (No RAG needed) ---
        if query.lower().strip() in msg_greetings:
            prompt_str = GREETINGS_PROMPT_TEMPLATE.format(greeting=query.title(), name=name)
            response = llm.invoke(prompt_str)
            return {'bot_message': response.content, 'citation': '', 'data_source_id': '', 'page': [], 'row': [], 'page_name': []}
        elif is_gratitude_message(query):
            response = llm.invoke(GRATITUDE_PROMPT_TEMPLATE.format(name=name))
            return {'bot_message': response.content, 'citation': '', 'data_source_id': '', 'page': [], 'row': [], 'page_name': []}
        # --- 2. Retrieve and Rank Documents ---
        ranked_docs, scores = retrieve_and_rank(query=query, project_id=project_id, embedding=embedding, k=10)
        # context_text = '\n\n---\n\n'.join(doc.page_content for doc in ranked_docs[:10])
        context_docs_for_chain = ranked_docs[:10]

        # --- 3. Prepare Chat History ---
        raw_history = []
        if conversation_id:
            # Assuming chat_history_limit is accessible (e.g., from settings or a global constant)
            chat_messages = ChatMessage.objects.filter(conversation_id=conversation_id).order_by('-created_at')[:chat_history_limit]
            raw_history = [(msg.user_message, ast.literal_eval(msg.bot_message).get('bot_message', '')) for msg in chat_messages]
            raw_history.reverse()

        formatted_history = [f"Human: {user_msg}\nAI: {ai_msg}" for user_msg, ai_msg in raw_history]
        chat_history_str = "\n\n".join(formatted_history) if raw_history else "No conversation history."

        # --- 4. Generate Response with LLM Chain ---
        prompt_template_str = generate_prompt_template_string(settings)  # Using the corrected helper function
        prompt = PromptTemplate(template=prompt_template_str, input_variables=['chat_history', 'context', 'custom_persona', 'question'])
        qa_chain = load_qa_chain(llm, chain_type="stuff", prompt=prompt)

        # Prepare the input dictionary with all necessary variables for the prompt
        input_data = {"input_documents": context_docs_for_chain, "question": query, "custom_persona": settings.custom_persona, "chat_history": chat_history_str}  # Ensure this attribute exists on settings

        # Invoke the QA chain to get the response
        response = qa_chain.invoke(input_data)
        response_text = response.get('output_text', '')  # Assuming 'output_text' is the key for the LLM's response

        # --- 5. Format and Return Final Response ---
        return format_response(
            response_text=response_text,
            settings=settings,
            query=query,
            scored_docs=ranked_docs,
            scores=scores,
        )
    except Exception as e:
        print(f"Error handling query: {str(e)}")
        traceback.print_exc()
        raise e
