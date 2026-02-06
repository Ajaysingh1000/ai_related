import json
import traceback

from progpt_backend.apps.db_models.models import ProjectsDatachunkprocess as DataChunkProcess
from processor import (
    PDFProcessor, CSVProcessor, ExcelProcessor, DocProcessor,
    PowerPointProcessor, ImageProcessor, TXTProcessor
)

# Mapping extensions to processor classes
processor_map = {
    "pdf": PDFProcessor, "csv": CSVProcessor, "xls": ExcelProcessor,
    "xlsx": ExcelProcessor, "doc": DocProcessor, "docx": DocProcessor,
    "ppt": PowerPointProcessor, "pptx": PowerPointProcessor,
    "img": ImageProcessor, "txt": TXTProcessor, "jpeg": ImageProcessor,
    "jpg": ImageProcessor, "png": ImageProcessor, "gif": ImageProcessor,
}

def handler(chunk_instance, context):
    """
    Handles processing of a single file chunk.
    """
    data_source_id = chunk_instance.data_source.id
    try:
        extension_type = chunk_instance.data_url.split(".")[-1].lower()
        
        processor_class = processor_map.get(extension_type)
        if not processor_class:
            raise ValueError(f"❌ {data_source_id} | Unsupported file extension: {extension_type}")

        documents = processor_class(chunk_instance).process()

        if documents is None:
            raise ValueError(f"⚠️ {data_source_id} | Processor returned None instead of a list of documents.")
        if not hasattr(documents, '__iter__'):
            raise TypeError(f"⚠️ {data_source_id} | Processor returned a non-iterable object.")

        parsed_text = []
        for doc in documents:
            if not hasattr(doc, 'metadata') or not hasattr(doc, 'page_content'):
                raise AttributeError(f"⚠️ {data_source_id} | Document missing 'metadata' or 'page_content' attribute.")
            parsed_text.append({
                "metadata": doc.metadata,
                "page_content": doc.page_content
            })

        chunk_instance.result_data = json.dumps(parsed_text)
        chunk_instance.status = DataChunkProcess.READY
        chunk_instance.save(update_fields=["result_data", "status"])

    except Exception as e:
        chunk_instance.status = DataChunkProcess.ERROR
        chunk_instance.error = str(e)[:1024]
        chunk_instance.save(update_fields=['status', 'error'])
        
        # Only print critical errors
        print(f"💥 {data_source_id} | Chunk {chunk_instance.id} failed | Error: {e}")
        raise e
