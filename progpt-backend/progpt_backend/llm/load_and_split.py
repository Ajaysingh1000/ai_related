from . import RecursiveCharacterTextSplitter, PDFPlumberLoader, difflib, Document
from .utils import remove_spaces
import traceback


def load_and_split_document_texts(loader, data_source_id, chunk_size=None, chunk_overlap=None, file_name=None):
    """
    Splits texts from all documents except pdf.
    """
    document = loader.load()
    for doc in document:
        doc.metadata['data_source_id'] = str(data_source_id)

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return text_splitter.split_documents(documents=document)


def load_and_split_pdf_text(
    loader,
    data_source_id,
    chunk_size=None,
    chunk_overlap=None,
    text=None,
    file_name=None,
    file_path=None,
):
    """
    Splits texts from all pdf.
    """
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

            doc.metadata['data_source_id'] = str(data_source_id)
            doc.metadata['source'] = file_name
        print(f'-- llmsherpa pdf loaded \n ✅✅✅✅text_len:: {len(text)} \n 😡😀😀doc_text_len:: {len(doc_text)}')
        # differ = difflib.Differ()
        # diff = list(differ.compare(text, doc_text))
        # words1 = text.split()
        # words2 = doc_text.split()
        # diff = list(difflib.ndiff(words1, words2))
        # changes = [word[2:] for word in diff if word[0] in ('+', '-')]
        # joined_phrase = ' '.join(changes)
        # to_append_doc = Document(
        #     page_content=joined_phrase,
        #     metadata={
        #         'data_source_id': str(data_source_id),
        #         'content_type': 'diff',
        #         'source': file_name,
        #     },
        # )
        # document.append(to_append_doc)

    except Exception as e:
        print(f'--- llmsherpa docs error {traceback.format_exc()}')
        print(f'An error occurred: {e}')

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    print(' -- ✅✅✅✅ text splitter done')
    return text_splitter.split_documents(documents=document)


def load_and_split_url_texts(loader, data_source_id, chunk_size=None, chunk_overlap=None, url=None):
    document = []
    try:
        document = loader.load()
        for doc in document:
            if doc.page_content:
                # Clean up page content
                doc.page_content = remove_spaces(doc.page_content.replace('\x00', ''))  # Remove null characters
                doc.page_content = ''.join(c for c in doc.page_content if c.isprintable())
            doc.metadata['data_source_id'] = str(data_source_id)
            doc.metadata['source'] = str(url)

    except Exception as e:
        print(f'An error occurred: {e}')

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return text_splitter.split_documents(documents=document)
