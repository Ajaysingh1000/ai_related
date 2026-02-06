import os
import re
import traceback
import json
from abc import ABC, abstractmethod
import tempfile
from progpt_backend.apps.db_models.models import (
    ProjectsProject as Project,
    ProjectsDatachunkprocess as DataChunkProcess,
    ProjectsDatasource as DataSource,
)
from langchain_community.document_loaders import ConfluenceLoader
from langchain.text_splitter import CharacterTextSplitter, TokenTextSplitter
from utils import decrypt_data
import traceback

from langchain_community.document_loaders import (
    LLMSherpaFileLoader,
    CSVLoader,
    UnstructuredPowerPointLoader,
    UnstructuredExcelLoader,
    Docx2txtLoader,
    TextLoader,
    PDFPlumberLoader,
)
from langchain_community.document_loaders.image import UnstructuredImageLoader
from langchain.text_splitter import (
    RecursiveCharacterTextSplitter,
    CharacterTextSplitter,
    TokenTextSplitter,
)

# from utils import remove_spaces
from typing import Any
from utils import OCRPDFLoader, OCRImageLoader,DocxLoader

PDF_PARSER_URL = os.getenv("LLM_SHERPA_URL") + "/api/parseDocument?renderFormat=all&applyOcr=yes"


class DataProcessor(ABC):
    def __init__(self, chunk_instance: DataChunkProcess, temporary_filepath: str = ""):
        self.chunk_instance = chunk_instance
        self.filepath = temporary_filepath if bool(temporary_filepath) else chunk_instance.data_url

    @abstractmethod
    def process(self):
        pass


class PDFProcessor(DataProcessor):
    def process(self, apply_ocr=False):
        print("--- pdf processor (llm sherpa started) --- ")
        loader = OCRPDFLoader(self.filepath, chunk_id=self.chunk_instance.id)
        # loader = LLMSherpaFileLoader(
        #     file_path=self.filepath,
        #     new_indent_parser=True,
        #     apply_ocr=apply_ocr,
        #     strategy="chunks",
        #     llmsherpa_api_url=PDF_PARSER_URL,
        # )
        return loader_and_splitter(
            loader=loader,
            chunk_instance=self.chunk_instance,
            data_source_id=self.chunk_instance.data_source.pk,
            chunk_size=2000,
            chunk_overlap=100,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
        )


class CSVProcessor(DataProcessor):
    def process(self):

        return loader_and_splitter(
            loader=CSVLoader(self.filepath, encoding="utf-8", csv_args={"delimiter": ","}),
            data_source_id=self.chunk_instance.data_source.pk,
            chunk_instance=self.chunk_instance,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
            chunk_size=2000,
            chunk_overlap=100,
        )


class ExcelProcessor(DataProcessor):
    def process(self):
        return loader_and_splitter(
            loader=UnstructuredExcelLoader(self.filepath, mode="elements"),
            data_source_id=self.chunk_instance.data_source.pk,
            chunk_instance=self.chunk_instance,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
            chunk_size=2000,
            chunk_overlap=100,
        )


class DocProcessor(DataProcessor):
    def process(self):
        loader = DocxLoader(self.filepath, chunk_id=self.chunk_instance.id)
        return loader_and_splitter(
            loader=loader,
            data_source_id=self.chunk_instance.data_source.pk,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
            chunk_instance=self.chunk_instance,
            chunk_size=2000,
            chunk_overlap=100,
        )


class PowerPointProcessor(DataProcessor):
    def process(self):
        return loader_and_splitter(
            loader=UnstructuredPowerPointLoader(self.filepath),
            data_source_id=self.chunk_instance.data_source.pk,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
            chunk_instance=self.chunk_instance,
            chunk_size=3000,
            chunk_overlap=100,
        )


class ImageProcessor(DataProcessor):
    def process(self):
        return loader_and_splitter(
            loader=OCRImageLoader(self.filepath),
            data_source_id=self.chunk_instance.data_source.pk,
            file_name=self.chunk_instance.data_source.name,
            file_path=self.filepath,
            chunk_instance=self.chunk_instance,
            chunk_size=3000,
            chunk_overlap=100,
        )


class TXTProcessor(DataProcessor):
    def process(self):
        return loader_and_splitter(
            loader=TextLoader(self.filepath),
            data_source_id=self.chunk_instance.data_source.pk,
            chunk_instance=self.chunk_instance,
            file_path=self.filepath,
            file_name=self.chunk_instance.data_source.name,
            chunk_size=2000,
            chunk_overlap=100,
        )


class URLProcessor(DataProcessor):
    def __init__(self, process_instance: DataChunkProcess, filepath: str):
        self.process_instance = process_instance
        self.filepath = filepath

    def process(self):
        return load_and_split_url_texts(
            TextLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=3000,
            chunk_overlap=50,
            url=self.process_instance.data_url,
            chunk_instance=self.process_instance,
        )


class ConfluenceProcessor:
    def __init__(self, chunk_instance):
        self.chunk_instance = chunk_instance
        self.config = self.chunk_instance.confluence_config

    def process(self):
        try:
            # Decrypt config
            confluence_url = decrypt_data(self.config.get('confluence_url'))
            username = decrypt_data(self.config.get('username'))
            api_key = decrypt_data(self.config.get('api_key'))
            space_key_list = self.config.get('space_key')  # list of [key, boolean]

            all_documents = []

            for space, include_attachments in space_key_list:

                if include_attachments is True:
                    loader = ConfluenceLoader(url=confluence_url, username=username, api_key=api_key, space_key=space, include_attachments=True, limit=100)  # passed at init
                    text_splitter = CharacterTextSplitter(chunk_size=6000, chunk_overlap=50)

                else:
                    loader = ConfluenceLoader(url=confluence_url, username=username, api_key=api_key, space_key=space, include_attachments=False, limit=100)
                    text_splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=50)

                docs = loader.load()

                # Add metadata
                for doc in docs:
                    doc.metadata['data_source_id'] = str(self.chunk_instance.data_source.id)
                    doc.metadata['source'] = str(confluence_url)
                    doc.metadata['chunk_id'] = str(self.chunk_instance.id)

                all_documents.extend(docs)

            # First-level split (character-based)
            # splitter = CharacterTextSplitter(chunk_size=6000, chunk_overlap=50)
            texts = text_splitter.split_documents(all_documents)

            # Optional second-level split (token-based)
            token_splitter = TokenTextSplitter(chunk_size=1000, chunk_overlap=10, encoding_name="cl100k_base")
            texts = token_splitter.split_documents(texts)

            print(f"🎯 ConfluenceProcessor: Total chunks = {len(texts)}")
            return texts

        except Exception as e:
            print(f"❌ Error in ConfluenceProcessor.process: {str(e)}")
            traceback.print_exc()
            raise


# class URLProcessor(DataProcessor):
#     def process(self):
#         return load_and_split_url_texts(
#             TextLoader(self.filepath),
#             data_source_id=self.process_instance.data_source.pk,
#             chunk_size=3000,
#             chunk_overlap=50,
#             url=self.process_instance.data_url,
#         )


def loader_and_splitter(
    loader,
    chunk_instance,
    data_source_id,
    chunk_size,
    chunk_overlap,
    file_name,
    file_path,
):
    try:
        print(f"🚀 loader_and_splitter: Started processing file — {file_name}")

        try:
            documents = loader.load()
            print(f"✅ loader_and_splitter: Successfully loaded {len(documents)} document(s) from {file_name}")
        except Exception as e:
            print(f"❌ loader_and_splitter: Loader failed for {file_name} | Error: {e}")
            raise e

        for doc in documents:
            if doc.page_content:
                doc.page_content = clean_text(doc.page_content)
                # print(f"📝 Cleaned content for a document | Length: {len(doc.page_content)} chars")
            doc.metadata["data_source_id"] = str(data_source_id)
            doc.metadata["source"] = file_name
            doc.metadata["chunk_id"] = str(chunk_instance.id)

        print(f"✂️ loader_and_splitter: Initializing text splitter | Chunk size: {chunk_size}, Overlap: {chunk_overlap}")
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        split_docs = text_splitter.split_documents(documents=documents)
        print(f"🎯 loader_and_splitter: Splitting complete | Total chunks: {len(split_docs)}")

        return split_docs

    except Exception as e:
        print(f"💥 loader_and_splitter: Error during loading/splitting | Error: {e}")
        traceback.print_exc()
        raise e


def load_and_split_url_texts(loader, data_source_id, chunk_size=None, chunk_overlap=None, url=None, chunk_instance=None):
    document = []
    try:
        document = loader.load()
        for doc in document:
            if doc.page_content:
                # Clean up page content
                doc.page_content = clean_text(doc.page_content)  # Remove null characters
                doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
            doc.metadata['data_source_id'] = str(data_source_id)
            doc.metadata['source'] = str(url)
            doc.metadata['chunk_id'] = str(chunk_instance.id)  # Assuming chunk_id is same as data_source_id for URL processing

    except Exception as e:
        print(f'An error occurred: {e}')

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return text_splitter.split_documents(documents=document)


def clean_text(text):
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = re.sub(r"\s+", " ", text).strip()
    return "".join(c for c in text if c.isprintable())


def create_data_source_dir(data_instance: DataSource):
    project_media_dir = os.path.join("/tmp", str(data_instance.project.id))
    data_source_dir = os.path.join(project_media_dir, str(data_instance.pk))
    os.makedirs(data_source_dir, exist_ok=True)
    return data_source_dir


def destructure_loaded_texts(document_texts):
    parsed_text = []
    for document in document_texts:
        parsed_text.append({'metadata': document.metadata, 'page_content': document.page_content})
    return json.dumps(parsed_text)


# def process_url(process_instance: DataChunkProcess, html_data: str) -> Any:
#     target_directory = create_data_source_dir(process_instance.data_source)
#     with tempfile.NamedTemporaryFile(delete=True, mode='w+', suffix='.txt', dir=target_directory) as temporary_file:
#         temporary_file.write(html_data)
#         temporary_file.flush()
#         temporary_file_path = os.path.join(target_directory, temporary_file.name)
#         processor = URLProcessor(process_instance, temporary_file_path)
#         return processor.process()
