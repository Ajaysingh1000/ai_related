from . import (
    Any,
    ABC,
    abstractmethod,
    LLMSherpaFileLoader,
    UnstructuredPowerPointLoader,
    CSVLoader,
    UnstructuredExcelLoader,
    Docx2txtLoader,
    UnstructuredImageLoader,
    TextLoader,
    tempfile,
    os,
)
from .load_and_split import load_and_split_document_texts, load_and_split_pdf_text, load_and_split_url_texts
from .const import PDF_PARSER_URL
from .utils import pdf_to_text, remove_spaces, create_data_source_dir
from projects.models import DataChunkProcess


class DataProcessor(ABC):
    def __init__(self, process_instance: DataChunkProcess, temporary_filepath: str = ''):
        self.process_instance = process_instance
        self.filepath = temporary_filepath if bool(temporary_filepath) else process_instance.data_url

    @abstractmethod
    def process(self):
        pass


class PDFProcessor(DataProcessor):
    def process(self):
        print('-- inside pdf processor => starting pytracrate')
        # text = pdf_to_text(self.filepath)
        text = ''
        print('-- starting llmsherpa')
        loader = LLMSherpaFileLoader(
            file_path=self.filepath,
            new_indent_parser=True,
            apply_ocr=False,
            strategy='chunks',
            llmsherpa_api_url=PDF_PARSER_URL,
        )
        print('-- llmsherpa loader done')
        return load_and_split_pdf_text(
            loader=loader,
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=2000,
            chunk_overlap=100,
            text=text,
            file_name=self.process_instance.data_source.name,
            file_path=self.filepath,
        )


class CSVProcessor(DataProcessor):
    def process(self):
        loader = CSVLoader(self.filepath, encoding='utf-8', csv_args={'delimiter': ','})
        return load_and_split_document_texts(
            loader,
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=2000,
            chunk_overlap=100,
        )


class ExcelProcessor(DataProcessor):
    def process(self):
        loader = UnstructuredExcelLoader(self.filepath, mode='elements')
        texts = loader.load()
        for doc in texts:
            if doc.page_content:
                # Clean up page content
                doc.page_content = remove_spaces(doc.page_content.replace('\x00', ''))  # Remove null characters
                doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
            doc.metadata['data_source_id'] = str(self.process_instance.data_source.id)
        return texts


class DocProcessor(DataProcessor):
    def process(self):
        return load_and_split_document_texts(
            Docx2txtLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=2000,
            chunk_overlap=100,
        )


class PowerPointProcessor(DataProcessor):
    def process(self):
        return load_and_split_document_texts(
            UnstructuredPowerPointLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=3000,
            chunk_overlap=100,
        )


class ImageProcessor(DataProcessor):
    def process(self):
        return load_and_split_document_texts(
            UnstructuredImageLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=3000,
            chunk_overlap=100,
        )


class TXTProcessor(DataProcessor):
    def process(self):
        return load_and_split_document_texts(
            TextLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=2000,
            chunk_overlap=100,
        )


class URLProcessor(DataProcessor):
    def process(self):
        return load_and_split_url_texts(
            TextLoader(self.filepath),
            data_source_id=self.process_instance.data_source.pk,
            chunk_size=3000,
            chunk_overlap=50,
            url=self.process_instance.data_url,
        )


class DataProcessing:
    processors = {
        'pdf': PDFProcessor,
        'csv': CSVProcessor,
        'xls': ExcelProcessor,
        'xlsx': ExcelProcessor,
        'doc': DocProcessor,
        'docx': DocProcessor,
        'ppt': PowerPointProcessor,
        'pptx': PowerPointProcessor,
        'img': ImageProcessor,
        'txt': TXTProcessor,
        'jpeg': ImageProcessor,
        'jpg': ImageProcessor,
        'png': ImageProcessor,
        'gif': ImageProcessor,
    }

    @classmethod
    def process_file(cls, process_instance: DataChunkProcess) -> Any:
        extension = process_instance.data_url.split('.')[-1].lower()
        processor_class = cls.processors.get(extension)

        if not processor_class:
            raise ValueError(f"Unsupported file type: {extension}")

        processor = processor_class(process_instance)  # Instantiate a new processor

        print(f'processor ready for {extension} => {process_instance.data_url}')
        return processor.process()

    @classmethod
    def process_url(cls, process_instance: DataChunkProcess, html_data: str) -> Any:
        target_directory = create_data_source_dir(process_instance.data_source)
        with tempfile.NamedTemporaryFile(delete=True, mode='w+', suffix='.txt', dir=target_directory) as temporary_file:
            temporary_file.write(html_data)
            temporary_file.flush()
            temporary_file_path = os.path.join(target_directory, temporary_file.name)
            processor = URLProcessor(process_instance, temporary_file_path)
            return processor.process()
