import PyPDF2
import zipfile
import xml.etree.ElementTree as ET
import chardet
import pandas as pd
import csv
from docx import Document
import msoffcrypto
import io
from projects.models import DataSource
import os
from datetime import datetime
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync


def create_error_data_instance(file_name, project_instance, request_user, error_message, source_name):
    if source_name == 'google_drive':
        source_type = DataSource.GoogleDrive
    if source_name == 'onedrive':
        source_type = DataSource.OneDrive
    if source_name == 'files':
        source_type = DataSource.Uploads

    return DataSource(project=project_instance, name=file_name, data_url=f'{project_instance.id}/{file_name}', crawled_status=DataSource.ERROR, type=source_type, updated_at=datetime.now(), created_at=datetime.now(), user=request_user, error_message=error_message)


class FileValidator:
    @staticmethod
    def check_xlsx_corruption_and_password(file_path):
        """Check Excel file for corruption and password protection"""
        result = {'is_corrupt': False, 'is_password_protected': False, 'errors': [], 'status': 'valid'}

        try:
            # Check file exists and not empty
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                result['is_corrupt'] = True
                result['errors'].append("File doesn't exist or is empty")
                result['status'] = 'corrupt'
                return result

            # Check ZIP structure
            try:
                with zipfile.ZipFile(file_path, 'r') as zip_file:
                    bad_file = zip_file.testzip()
                    if bad_file:
                        result['is_corrupt'] = True
                        result['errors'].append(f"Corrupt ZIP entry: {bad_file}")
                        result['status'] = 'corrupt'
                        return result
            except zipfile.BadZipFile:
                result['is_corrupt'] = True
                result['errors'].append("Invalid ZIP file structure")
                result['status'] = 'corrupt'
                return result

        except Exception as e:
            result['errors'].append(f"Unexpected error: {str(e)}")

        return result

    @staticmethod
    def check_pdf_corruption_and_password(file_path):
        """Check PDF file for corruption and password protection"""
        result = {'is_corrupt': False, 'is_password_protected': False, 'errors': [], 'status': 'valid'}

        try:
            # Check file exists
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                result['is_corrupt'] = True
                result['errors'].append("File doesn't exist or is empty")
                result['status'] = 'corrupt'
                return result

            # Check PDF header
            with open(file_path, 'rb') as f:
                header = f.read(8)
                if not header.startswith(b'%PDF-'):
                    result['is_corrupt'] = True
                    result['errors'].append("Invalid PDF header")
                    result['status'] = 'corrupt'
                    return result

            # Check with PyPDF2
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)

                if pdf_reader.is_encrypted:
                    # Try decrypting with empty password
                    if pdf_reader.decrypt('') == 0:
                        # decryption failed, truly password protected
                        result['is_password_protected'] = True
                        result['status'] = 'password_protected'
                    else:
                        # decrypted successfully with empty password
                        result['is_password_protected'] = False

                # Try to access pages to check for corruption
                try:
                    if len(pdf_reader.pages) == 0:
                        result['is_corrupt'] = True
                        result['errors'].append("No pages found in PDF")
                        result['status'] = 'corrupt'
                except Exception as e:
                    if not result['is_password_protected']:
                        result['is_corrupt'] = True
                        result['errors'].append(f"Cannot read PDF pages: {str(e)}")
                        result['status'] = 'corrupt'

        except Exception as e:
            print(e)

        return result

    @staticmethod
    def check_docx_corruption_and_password(file_path):
        """Check DOCX file for corruption and password protection"""
        result = {'is_corrupt': False, 'is_password_protected': False, 'errors': [], 'status': 'valid'}

        try:
            # Check file exists
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                result['is_corrupt'] = True
                result['errors'].append("File doesn't exist or is empty")
                result['status'] = 'corrupt'
                return result

            # Check ZIP structure
            try:
                with zipfile.ZipFile(file_path, 'r') as zip_file:
                    bad_file = zip_file.testzip()
                    if bad_file:
                        result['errors'].append(f"Corrupt ZIP entry: {bad_file}")
                        result['is_corrupt'] = True
                        result['status'] = 'corrupt'
                    # Check essential files
                    essential_files = ['word/document.xml', '[Content_Types].xml']
                    for essential in essential_files:
                        if essential not in zip_file.namelist():
                            result['errors'].append(f"Missing essential file: {essential}")
                            result['is_corrupt'] = True
                            result['status'] = 'corrupt'

            except zipfile.BadZipFile:
                result['errors'].append("Invalid ZIP file structure")

            except Exception as e:
                result['errors'].append(f"ZIP validation error: {e}")

            try:
                with zipfile.ZipFile(file_path, 'r') as zip_file:
                    document_xml = zip_file.read('word/document.xml')
                    ET.fromstring(document_xml)
            except ET.ParseError:
                result['errors'].append("Invalid XML structure in document.xml")
                result['is_corrupt'] = True
                result['status'] = 'corrupt'
            except Exception as e:
                result['errors'].append(f"XML validation error: {e}")
                result['is_corrupt'] = True
                result['status'] = 'corrupt'

            # Try to open with python-docx
            try:
                doc = Document(file_path)
                # Successfully opened, check for content
                if not doc.paragraphs:
                    result['errors'].append("No paragraphs found in document")

            except Exception as e:
                if "password" in str(e).lower() or "encrypted" in str(e).lower():
                    result['is_password_protected'] = True
                    result['status'] = 'password_protected'
                else:
                    result['is_corrupt'] = True
                    result['errors'].append(f"Document corruption detected: {str(e)}")
                    result['status'] = 'corrupt'

        except Exception as e:
            result['is_corrupt'] = True
            result['errors'].append(f"Unexpected error: {str(e)}")
            result['status'] = 'corrupt'

        return result

    @staticmethod
    def check_csv_corruption(file_path):
        """Check CSV file for corruption"""
        result = {'is_corrupt': False, 'is_password_protected': False, 'errors': [], 'status': 'valid'}  # CSV doesn't support password protection natively

        try:
            # Check file exists
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                result['is_corrupt'] = True
                result['errors'].append("File doesn't exist or is empty")
                result['status'] = 'corrupt'
                return result

            # Detect encoding
            with open(file_path, 'rb') as f:
                raw_data = f.read()
                encoding_result = chardet.detect(raw_data)
                if not encoding_result['encoding'] or encoding_result['confidence'] < 0.7:
                    result['is_corrupt'] = True
                    result['errors'].append("Poor encoding detection - file may be corrupted")
                    result['status'] = 'corrupt'
                    return result

                detected_encoding = encoding_result['encoding']

            # Try to parse CSV
            try:
                with open(file_path, 'r', encoding=detected_encoding) as f:
                    reader = csv.reader(f)
                    rows = list(reader)
                if not rows:
                    result['is_corrupt'] = True
                    result['errors'].append("No data found in CSV")
                    result['status'] = 'corrupt'

            except UnicodeDecodeError:
                result['is_corrupt'] = True
                result['errors'].append("Unicode decode error - file may be corrupted")
                result['status'] = 'corrupt'

        except Exception as e:
            result['is_corrupt'] = True
            result['errors'].append(f"CSV processing error: {str(e)}")
            result['status'] = 'corrupt'

        return result

    @staticmethod
    def validate_file(file_path, file_name):
        """Main validation function that routes to appropriate validator"""
        file_extension = os.path.splitext(file_name)[1].lower()

        if file_extension == '.xlsx':
            return FileValidator.check_xlsx_corruption_and_password(file_path)
        elif file_extension == '.pdf':
            return FileValidator.check_pdf_corruption_and_password(file_path)
        elif file_extension == '.docx':
            return FileValidator.check_docx_corruption_and_password(file_path)
        elif file_extension == '.csv':
            return FileValidator.check_csv_corruption(file_path)
        else:
            return {'is_corrupt': False, 'is_password_protected': False, 'errors': [], 'status': 'valid'}


def send_crawl_status_to_channel_layer(project_id, ds_id):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(f"project_crawl_status_{project_id}", {"type": "notify.crawl.status.update", "ds_id": ds_id})
