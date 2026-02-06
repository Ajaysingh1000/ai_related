from . import Enum
from django.conf import settings
from progpt_backend.utils import get_configured_pytesseract


OPENAI_TOKENIZER_MODEL = 'cl100k_base'
OPENAI_TEXT_EMBEDDINGS_MODEL = 'text-embedding-ada-002'

DATABASE_PORT = settings.DATABASE_PORT
DATABASE_PASSWORD = settings.DATABASE_PASSWORD
DATABASE_NAME_EMBEDDINGS = settings.DATABASE_NAME_EMBEDDINGS
DATABASE_USER = settings.DATABASE_USER
DATABASE_HOST = settings.DATABASE_HOST
DATABASE_NAME_HISTORY = settings.DATABASE_NAME_HISTORY
OPENAI_API_KEY = settings.OPENAI_API_KEY
LLM_SHERPA_URL = settings.LLM_SHERPA_URL

VECTOR_DB_CONNECTION_STRING = f'postgresql://{DATABASE_USER}:{DATABASE_PASSWORD}@{DATABASE_HOST}:{DATABASE_PORT}/{DATABASE_NAME_EMBEDDINGS}'

pytesseract = get_configured_pytesseract()

PDF_PARSER_URL = LLM_SHERPA_URL + '/api/parseDocument?renderFormat=all&applyOcr=yes'


class FileExt(Enum):
    PDF = 'pdf'
    CSV = 'csv'
    XLSX = 'xlsx'
    DOCX = 'docx'

    @classmethod
    def from_extension(cls, ext: str):
        ext = ext.lower()
        if ext in ["xls", "xlsx"]:
            ext = "xlsx"
        if ext in ["doc", "docx"]:
            ext = "docx"
        return cls(ext)


FILE_EXTENSIONS = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar')

NUM_WORKERS = 4
