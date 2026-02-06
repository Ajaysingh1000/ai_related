from abc import ABC, abstractmethod
import os
import json
import boto3
import traceback
from typing import List, Tuple, Optional
from PyPDF2 import PdfReader, PdfWriter

from utils import get_or_create_datasource_instance_dir, download_file, get_s3_instance

from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsDatachunkprocess as DataChunkProcess,
)

AWS_REGION = os.environ.get("AWS_REGION_LAMBDA", "ap-south-1")
sqs_client = boto3.client("sqs", region_name=AWS_REGION)
Q2_CRAWLER_SQS = os.environ.get("Q2_CRAWLER_SQS")
EFS_MOUNT = os.environ.get('EFS_MOUNT', '/mnt/efs')


class ChunkProcessor(ABC):
    """Abstract base class for file chunk processors"""

    @abstractmethod
    def can_process(self, file_extension: str) -> bool:
        """Check if this processor can handle the given file extension"""
        pass

    @abstractmethod
    def process(self, data_instance, file_path: str, file_name: str, file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
        """Process the file and return list of chunk processes"""
        pass


class PDFChunkProcessor(ChunkProcessor):
    """Processor for PDF files"""

    def can_process(self, file_extension: str) -> bool:
        return file_extension == ".pdf"

    def process(self, data_instance, file_path: str, file_name: str, file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
        print(f"Processing PDF: {file_name}")

        reader = PdfReader(file_path)
        total_pages = len(reader.pages)
        start_page = 0
        chunk_index = 0
        chunks_to_create = []

        chunk_file_dir = get_or_create_datasource_instance_dir(data_instance, chunk_folder=True)

        while start_page < total_pages:
            end_page = min(start_page + page_chunk_size, total_pages)
            writer = PdfWriter()

            # Add pages to chunk
            for page_num in range(start_page, end_page):
                writer.add_page(reader.pages[page_num])

            # Generate chunk filename
            cfn = f"{data_instance.pk}-[{start_page}-{end_page}]-{total_pages}.pdf"
            chunk_file_path = os.path.join(chunk_file_dir, cfn)

            # Write chunk to disk
            with open(chunk_file_path, "wb") as chunk_file:
                writer.write(chunk_file)

            # Prepare DataChunkProcess instance
            chunks_to_create.append(DataChunkProcess(data_source_id=data_instance.pk, data_url=chunk_file_path, name=cfn, chunk_index=chunk_index, start_page=start_page, end_page=end_page, status=DataChunkProcess.PENDING))

            start_page = end_page
            chunk_index += 1

        return chunks_to_create


class DOCXChunkProcessor(ChunkProcessor):
    """Processor for DOCX files - placeholder for future implementation"""

    def can_process(self, file_extension: str) -> bool:
        return file_extension in [".docx", ".doc"]

    def process(self, data_instance, file_path: str, file_name: str, file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
        print(f"Processing DOCX: {file_name}")

        # TODO: Implement DOCX chunking logic
        # For now, treat as single chunk
        return [DataChunkProcess(data_source_id=data_instance.pk, data_url=file_path, name=file_name, chunk_index=0, start_page=0, end_page=0, status=DataChunkProcess.PENDING)]


class ExcelChunkProcessor(ChunkProcessor):
    """Processor for Excel files - placeholder for future implementation"""

    def can_process(self, file_extension: str) -> bool:
        return file_extension in [".xlsx", ".xls"]

    def process(self, data_instance, file_path: str, file_name: str, file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
        print(f"Processing Excel: {file_name}")

        # TODO: Implement Excel chunking logic (by sheets, rows, etc.)
        # For now, treat as single chunk
        return [DataChunkProcess(data_source_id=data_instance.pk, data_url=file_path, name=file_name, chunk_index=0, start_page=0, end_page=0, status=DataChunkProcess.PENDING)]


class DefaultChunkProcessor(ChunkProcessor):
    """Default processor for unsupported file types"""

    def can_process(self, file_extension: str) -> bool:
        return True  # Always can process as fallback

    def process(self, data_instance, file_path: str, file_name: str, file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
        print(f"Processing file with default processor: {file_name}")

        return [DataChunkProcess(data_source_id=data_instance.pk, data_url=file_path, name=file_name, chunk_index=0, start_page=0, end_page=0, status=DataChunkProcess.PENDING)]


class ChunkProcessorFactory:
    """Factory for creating appropriate chunk processors"""

    def __init__(self):
        self.processors = [PDFChunkProcessor(), DOCXChunkProcessor(), ExcelChunkProcessor(), DefaultChunkProcessor()]  # Keep as last (fallback)

    def get_processor(self, file_extension: str) -> ChunkProcessor:
        """Get the appropriate processor for the file extension"""
        for processor in self.processors:
            if processor.can_process(file_extension):
                return processor

        # This should never happen due to DefaultChunkProcessor
        return self.processors[-1]

    def register_processor(self, processor: ChunkProcessor):
        """Register a new processor (insert before default processor)"""
        self.processors.insert(-1, processor)


class FileHandler:
    """Main file handler class"""

    def __init__(self, page_chunk_size: int = 15):
        self.factory = ChunkProcessorFactory()
        self.page_chunk_size = page_chunk_size

    def process_file(self, data_instance) -> dict:
        """Process a file and create chunks"""
        try:
            print(f"--- file_handler:: started for {data_instance.pk} ---")

            # Get file metadata from appropriate source
            file_path, file_name, file_extension = self._get_file_metadata(data_instance)

            # Get appropriate processor
            processor = self.factory.get_processor(file_extension)

            # Process file into chunks
            chunks_to_create = processor.process(data_instance, file_path, file_name, file_extension, self.page_chunk_size)

            # Bulk create all chunk processes
            if chunks_to_create:
                created_chunks = DataChunkProcess.objects.bulk_create(chunks_to_create)
                chunks_to_send = []

                for chunk in created_chunks:
                    chunks_to_send.append(chunk)
                    if len(chunks_to_send) == 10:
                        sqs_client.send_message_batch(QueueUrl=Q2_CRAWLER_SQS, Entries=[{"Id": str(chunk.id), "MessageBody": json.dumps({"data_source_id": chunk.data_source.pk, "chunk_id": chunk.id, "chunk_name": chunk.name})} for chunk in chunks_to_send])  # Must be unique within batch
                        chunks_to_send = []

                # Send any remaining chunks
                if chunks_to_send:
                    sqs_client.send_message_batch(QueueUrl=Q2_CRAWLER_SQS, Entries=[{"Id": str(chunk.id), "MessageBody": json.dumps({"data_source_id": chunk.data_source.pk, "chunk_id": chunk.id, "chunk_name": chunk.name})} for chunk in chunks_to_send])

                print(f"Created {len(created_chunks)} chunk processes in bulk")
                return {"success": True, "chunks_created": len(created_chunks)}

            return {"success": True, "chunks_created": 0}

        except Exception as e:
            print(f"Error in file_handler: {str(e)}")
            traceback.print_exc()
            raise e

    def _get_file_metadata(self, data_instance) -> Tuple[str, str, str]:
        """Get file metadata from appropriate source"""
        if data_instance.type in {DataSource.Uploads, DataSource.AWS_S3}:
            s3_instance = get_s3_instance(data_instance)
            file_path, file_name, file_size, file_extension = download_file(data_instance, s3_instance)
        else:
            # Get from EFS
            if data_instance.data_url.startswith("/progpt-backend/media/"):
                relative_path = data_instance.data_url[len("/progpt-backend/media/") :]
                file_path = os.path.join(EFS_MOUNT, relative_path)
            else:
                # fallback if data_url is not in expected format
                file_path = os.path.join(EFS_MOUNT, data_instance.data_url.lstrip("/"))

            file_name = os.path.basename(file_path)
            file_extension = os.path.splitext(file_path)[1].lower()
            print(f"EFS File extension(google drive and one drive): {file_path} -> {file_extension}")

        return file_path, file_name, file_extension


def handler(data_instance, page_chunk_size: int = 10, **kwargs):
    """Main entry point for file handling"""
    page_chunk_size = int(os.environ.get("PAGE_CHUNK_SIZE", 15))
    handler = FileHandler(page_chunk_size)
    return handler.process_file(data_instance)


# Example of how to add a new processor in the future:
# class PPTXChunkProcessor(ChunkProcessor):
#     """Processor for PowerPoint files"""

#     def can_process(self, file_extension: str) -> bool:
#         return file_extension in [".pptx", ".ppt"]

#     def process(self, data_instance, file_path: str, file_name: str,
#                 file_extension: str, page_chunk_size: int = 10) -> List['DataChunkProcess']:
#         print(f"Processing PowerPoint: {file_name}")

#         # TODO: Implement PPTX chunking logic (by slides)
#         # For now, treat as single chunk
#         return [DataChunkProcess(
#             data_source=data_instance,
#             data_url=file_path,
#             name=file_name,
#             chunk_index=0,
#             start_page=0,
#             end_page=0,
#             status=DataChunkProcess.PENDING
#         )]

# To add the new processor:
# handler = FileHandler()
# handler.factory.register_processor(PPTXChunkProcessor())
