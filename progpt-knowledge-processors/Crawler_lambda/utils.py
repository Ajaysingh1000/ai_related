import traceback
from langchain.schema import Document
from langchain_community.document_loaders import Docx2txtLoader
from pdf2image import convert_from_path
import pytesseract
import requests
from urllib.parse import urlsplit, urlunsplit, quote, urlparse, urljoin
from cryptography.fernet import Fernet
import os
import requests
import re
import boto3
import fitz
import uuid
from pathlib import Path
import difflib
import zipfile
import subprocess
import shutil

# Pillow is also a dependency for pytesseract to handle image objects
from PIL import Image


class DocxLoader:
    def __init__(self, docx_path, **kwargs):
        """
        Loader that converts DOCX to LangChain Documents.
        """
        self.docx_path = docx_path
        self.chunk_id = kwargs.get("chunk_id", None)

    def load(self):
        """
        Process the DOCX and return a list of LangChain Document objects.
        """
        try:
            # Step 1: Load raw text from DOCX
            docx_loader = Docx2txtLoader(self.docx_path)
            raw_documents = docx_loader.load()  # This returns a list of Document objects
            # Step 2: Convert to Markdown (and upload images)
            md_text_path = self.convert_docx_to_markdown_and_upload(self.docx_path, str(os.getenv("AWS_STORAGE_IMAGE_BUCKET_NAME")))

            # Step 3: Read markdown text
            with open(md_text_path, 'r', encoding='utf-8') as f:
                md_text = f.read()

            # Step 4: Combine raw text and markdown
            combined_content = combined_text(raw_documents, md_text)

            # Step 5: Create a new LangChain Document
            doc = Document(page_content=combined_content, metadata={"source": self.docx_path})

            documents = [doc]
            print(f"🎯 DocxLoader: DOCX processing complete — {len(documents)} document(s) created.")
            return documents

        except Exception as e:
            print(f"❌ DocxLoader: Fatal error during processing!\nError: {e}\n{traceback.format_exc()}")
            raise Exception("DocxLoader failed to process the DOCX file.")

    def convert_docx_to_markdown_and_upload(self, file_path, bucket_name) -> list[str]:
        """
        Extract text and images from DOCX, upload images to S3,
        and save content (Markdown style) into a .txt file.
        Returns: list of paths to the created .txt files.
        """

        docx_path = Path(file_path)
        if not docx_path.exists() or docx_path.suffix.lower() != ".docx":
            raise FileNotFoundError("File does not exist or is not a DOCX")

        docx_path_str = str(docx_path)
        matches = re.findall(r'([0-9a-fA-F-]{36})', docx_path_str)
        project_id = matches[0] if len(matches) > 0 else "default"
        data_source_id = matches[1] if len(matches) > 1 else "default"
        image_folder = os.path.join(os.getenv('EFS_MOUNT', '/mnt/efs'), "media/lambda", "temp_images", str(project_id), str(data_source_id))
        Path(image_folder).mkdir(parents=True, exist_ok=True)

        s3_client = boto3.client('s3', aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID_LAMBDA'), aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY_LAMBDA'), region_name=os.getenv('AWS_REGION_LAMBDA'))

        try:
            # Step 1: Extract images from DOCX and upload to S3
            image_references = {}
            with zipfile.ZipFile(docx_path, 'r') as docx_zip:
                for file in docx_zip.namelist():
                    if file.startswith('word/media/'):
                        original_image_name = Path(file).name
                        img_name = f"{uuid.uuid4().hex}_{original_image_name}"
                        local_img_path = Path(image_folder) / img_name

                        # Extract image locally
                        docx_zip.extract(file, image_folder)
                        extracted_path = Path(image_folder) / file
                        extracted_path.rename(local_img_path)

                        # Upload to S3
                        s3_key = f"temp_images/{project_id}/{img_name}"
                        s3_client.upload_file(str(local_img_path), str(bucket_name), s3_key)
                        s3_url = f"{os.getenv('CLOUD_FRONT_URL')}{s3_key}"

                        # Store reference for markdown replacement
                        image_references[original_image_name] = s3_url

                        # Clean up local file
                        local_img_path.unlink(missing_ok=True)
                        print(f"✅ Uploaded image {original_image_name} to S3")

            # Clean up extracted word folder structure
            try:
                word_folder = Path(image_folder) / 'word'
                if word_folder.exists():
                    shutil.rmtree(word_folder)
            except:
                pass

            # Step 2: Convert DOCX to Markdown using Pandoc
            md_path = docx_path.with_suffix('.md')
            try:
                subprocess.run(['pandoc', str(docx_path), '-f', 'docx', '-t', 'gfm', '-s', '--extract-media', str(image_folder), '-o', str(md_path)], check=True)  # GitHub-Flavored Markdown
                print(f"✅ Markdown file created: {md_path}")
            except subprocess.CalledProcessError as e:
                print(f"⚠️ Pandoc conversion failed: {e}")
                # Fallback: create basic markdown from docx text
                fallback_loader = Docx2txtLoader(str(docx_path))
                docs = fallback_loader.load()
                md_content = docs[0].page_content if docs else "No content extracted"
                md_path.write_text(md_content, encoding='utf-8')

            # Step 3: Update Markdown to reference S3 URLs
            with open(md_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Replace image references with S3 URLs
            for original_name, s3_url in image_references.items():
                # Handle markdown image syntax
                content = re.sub(rf'!\[([^\]]*)\]\(media/{re.escape(original_name)}\)', rf'![\1]({s3_url})', content)
                # Handle HTML img tags
                content = re.sub(rf'src="media/{re.escape(original_name)}"', rf'src="{s3_url}"', content)
                # Handle any relative paths
                content = re.sub(rf'{re.escape(original_name)}', s3_url, content)

            # Step 4: Save final markdown content to .txt file
            output_txt_path = docx_path.parent / f"{docx_path.stem}_content.txt"

            # Format as structured markdown
            formatted_content = f"## {docx_path.stem}\n\n{content}"

            output_txt_path.write_text(formatted_content, encoding="utf-8")
            print(f"✅ Saved DOCX content to {output_txt_path}")

            # Clean up temporary markdown file
            if md_path.exists():
                md_path.unlink()

            return str(output_txt_path)

        except Exception as e:
            print(f"❌ Error in convert_docx_to_markdown_and_upload: {e}")
            # Fallback: return basic text extraction
            try:
                fallback_loader = Docx2txtLoader(str(docx_path))
                docs = fallback_loader.load()
                fallback_content = docs[0].page_content if docs else "No content extracted"

                fallback_txt_path = docx_path.parent / f"{docx_path.stem}_fallback.txt"
                fallback_txt_path.write_text(f"## {docx_path.stem}\n\n{fallback_content}", encoding="utf-8")
                return str(fallback_txt_path)
            except Exception as fallback_error:
                print(f"❌ Fallback also failed: {fallback_error}")
                raise e
        finally:
            try:
                temp_folder = Path(os.path.join(os.getenv('EFS_MOUNT', '/mnt/efs'), "media/lambda", "temp_images", str(project_id), str(data_source_id)))
                if temp_folder.exists():
                    shutil.rmtree(temp_folder)
                    print(f"✅ Cleaned up temp folder: {temp_folder}")
            except Exception as cleanup_error:
                print(f"⚠️ Cleanup failed: {cleanup_error}")


class OCRPDFLoader:
    def __init__(self, pdf_path, **kwargs):
        """
        Loader that converts PDF to LangChain Documents using OCR.
        """
        self.pdf_path = pdf_path
        self.chunk_id = kwargs.get("chunk_id", None)

    def load(self):
        """
        Process the PDF and return a list of LangChain Document objects.
        """
        try:
            print(f"📄 OCRPDFLoader: chunk ID:{self.chunk_id} || Starting PDF to image conversion — {self.pdf_path}")
            images = convert_from_path(self.pdf_path)
            print(f"🖼️ OCRPDFLoader: Successfully converted {len(images)} page(s) to image(s).")

            documents = []
            markdown_texts = self.convert_to_markdown_and_upload(self.pdf_path, str(os.getenv("AWS_STORAGE_IMAGE_BUCKET_NAME")))

            # Extract actual page range from filename if it's a chunk
            pdf_path = Path(self.pdf_path)
            page_range_match = re.search(r'\[(\d+)-(\d+)\]', pdf_path.stem)
            start_page = int(page_range_match.group(1)) if page_range_match else 1
            
            for page_index, (image, md_text_path) in enumerate(zip(images, markdown_texts)):
                actual_page_num = start_page + page_index
                try:
                    print(f"🔍 OCRPDFLoader: Performing OCR on page {actual_page_num}...")
                    page_text = pytesseract.image_to_string(image)
                    print(f"✅ OCRPDFLoader: chunk ID:{self.chunk_id} || Extracted {len(page_text)} character(s) from page {actual_page_num}.")
                    if self.pdf_path.lower().endswith('.pdf'):
                        with open(md_text_path, 'r', encoding='utf-8') as f:
                            md_text = f.read()
                        page_text = combined_text(page_text, md_text)

                    doc = Document(page_content=page_text, metadata={"page_number": actual_page_num, "source": self.pdf_path})
                    documents.append(doc)
                except Exception as page_error:
                    print(f"⚠️ OCRPDFLoader: Error processing page {actual_page_num}: {page_error}")

            print(f"🎯 OCRPDFLoader: OCR complete — {len(documents)} document(s) created.")
            return documents

        except Exception as e:
            print(f"❌ OCRPDFLoader: Fatal error during processing!\nError: {e}\n{traceback.format_exc()}")
            raise Exception("OCRPDFLoader failed to process the PDF.")

    def convert_to_markdown_and_upload(self, file_path, bucket_name) -> list[str]:
        """
        Extract text and images from each page of the PDF, upload images to S3,
        and save each page's content (Markdown style) into separate .txt files.
        Returns: list of paths to the created .txt files.
        """
        try:
            pdf_path = Path(file_path)
            if not pdf_path.exists() or pdf_path.suffix.lower() != ".pdf":
                raise FileNotFoundError("File does not exist or is not a PDF")
            pdf_path_str = str(pdf_path)
            matches = re.findall(r'([0-9a-fA-F-]{36})', pdf_path_str)
            project_id = matches[0] if len(matches) > 0 else "default"
            data_source_id = matches[1] if len(matches) > 1 else "default"
            
            # Extract actual page range from filename if it's a chunk
            page_range_match = re.search(r'\[(\d+)-(\d+)\]', pdf_path.stem)
            start_page = int(page_range_match.group(1)) if page_range_match else 1
            image_folder = os.path.join(os.getenv('EFS_MOUNT', '/mnt/efs'), "media/lambda", "temp_images", str(project_id), str(data_source_id))
            Path(image_folder).mkdir(parents=True, exist_ok=True)

            s3_client = boto3.client('s3', aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID_LAMBDA'), aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY_LAMBDA'), region_name=os.getenv('AWS_REGION_LAMBDA'))
            doc = fitz.open(pdf_path)
            page_txt_paths = []

            for page_index in range(doc.page_count):
                actual_page_num = start_page + page_index
                page = doc[page_index]
                content_items = []

                # Extract images
                for img in page.get_images(full=True):
                    xref = img[0]
                    pix = fitz.Pixmap(doc, xref)
                    if pix.n - pix.alpha < 4:  # RGB or grayscale
                        img_name = f"{uuid.uuid4().hex}.png"
                        local_img_path = Path(image_folder) / img_name
                        pix.save(local_img_path)

                        # Check file size and compress if > 200KB
                        if local_img_path.stat().st_size > 200 * 1024:  # 200KB
                            pil_img = Image.open(local_img_path)
                            target_size = 200 * 1024

                            # Binary search for optimal dimensions
                            low, high = 0.1, 1.0
                            best_scale = 0.1

                            while high - low > 0.01:
                                mid = (low + high) / 2
                                new_width = int(pil_img.width * mid)
                                new_height = int(pil_img.height * mid)
                                resized_img = pil_img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                                resized_img.save(local_img_path, "PNG", optimize=True)

                                if local_img_path.stat().st_size <= target_size:
                                    best_scale = mid
                                    low = mid
                                else:
                                    high = mid

                            # Final save with best scale
                            final_width = int(pil_img.width * best_scale)
                            final_height = int(pil_img.height * best_scale)
                            pil_img.resize((final_width, final_height), Image.Resampling.LANCZOS).save(local_img_path, "PNG", optimize=True)

                        # Upload to S3
                        s3_key = f"temp_images/{project_id}/{img_name}"
                        s3_client.upload_file(str(local_img_path), bucket_name, s3_key)
                        s3_url = f"{os.getenv('CLOUD_FRONT_URL')}{s3_key}"

                        # Position
                        rects = page.get_image_rects(xref)
                        top = rects[0].y0 if rects else 0

                        content_items.append({"type": "image", "content": f"![image]({s3_url})", "top": top})

                        local_img_path.unlink(missing_ok=True)
                    pix = None

                # Extract text
                for block in page.get_text("dict")["blocks"]:
                    if "lines" in block:
                        text = ""
                        for line in block["lines"]:
                            for span in line["spans"]:
                                text += span["text"]
                            text += "\n"
                        if text.strip():
                            content_items.append({"type": "text", "content": text.strip(), "top": block["bbox"][1]})

                # Sort content by vertical position
                content_items.sort(key=lambda x: x["top"])

                # Build Markdown lines for this page
                page_markdown = [f"## Page {actual_page_num}"]
                page_markdown += [item["content"] for item in content_items]

                # Save this page to a .txt file
                output_txt_path = pdf_path.parent / f"{pdf_path.stem}_page{actual_page_num}.txt"
                output_txt_path.write_text("\n\n".join(page_markdown), encoding="utf-8")
                page_txt_paths.append(str(output_txt_path))
                print(f"✅ Saved page {actual_page_num} to {output_txt_path}")

            doc.close()
            return page_txt_paths
        except Exception as e:
            print(f"❌ Error during PDF conversion: {e}")
            traceback.print_exc()
            raise e
        finally:
            try:
                temp_folder = Path(os.path.join(os.getenv('EFS_MOUNT', '/mnt/efs'), "media/lambda", "temp_images", str(project_id), str(data_source_id)))
                if temp_folder.exists():
                    shutil.rmtree(temp_folder)
                    print(f"✅ Cleaned up temp folder: {temp_folder}")
            except Exception as cleanup_error:
                print(f"⚠️ Cleanup failed: {cleanup_error}")


class OCRImageLoader:
    def __init__(self, image_path, **kwargs):
        """
        Loader that converts PDF to LangChain Documents using OCR.
        """
        self.image_path = image_path
        self.chunk_id = kwargs.get("chunk_id", None)

    def load(self):
        try:
            image_txt = pytesseract.image_to_string(Image.open(self.image_path))
            print(f"✅ OCRImageLoader: chunk ID:{self.chunk_id} || Extracted {len(image_txt)} character(s) from image.")
            return [Document(page_content=image_txt, metadata={"source": self.image_path})]
        except Exception as e:
            print(f"❌ OCRImageLoader: Fatal error during processing!\nError: {e}\n{traceback.format_exc()}")
            raise Exception("OCRPDFLoader failed to process the PDF.")


def get_sqs_client():
    """
    Returns an SQS client configured with the AWS region from environment variables.
    """
    import boto3
    import os

    aws_region = os.environ.get("AWS_REGION", "us-east-1")
    return boto3.client("sqs", region_name=aws_region)


SECRET_KEY = os.environ.get('ENCRYPTION_KEY')
print(f'SECRET_KEY: {SECRET_KEY}')
cipher_suite = Fernet(SECRET_KEY.encode()) if SECRET_KEY else None


def decrypt_data(encrypted_data: str) -> str:
    """Decrypts the given string using Fernet encryption."""
    if not cipher_suite:
        raise ValueError("Encryption key not found in environment variables")
    return cipher_suite.decrypt(encrypted_data.encode()).decode()


def clean_up_file(project_id):
    try:
        import shutil

        temp_folder = Path(f"temp_images/{project_id}")
        if temp_folder.exists():
            shutil.rmtree(temp_folder)
            print(f"✅ Cleaned up temp folder: {temp_folder}")
    except Exception as cleanup_error:
        print(f"⚠️ Cleanup failed: {cleanup_error}")


def combined_text(ocr_text, md_text):
    """
    Combine the OCR text with the markdown text file using + then - rule,
    skipping lines that match page markers like "--- Page N ---".
    """
    # Handle list of documents
    if isinstance(ocr_text, list):
        ocr_text = "\n".join(doc.page_content for doc in ocr_text)
    
    # Compute diff on a per-line basis
    differ = difflib.Differ()
    left_lines = ocr_text.splitlines()
    right_lines = md_text.splitlines()
    diff = list(differ.compare(left_lines, right_lines))

    # Page marker filter
    page_marker_pattern = re.compile(r"^--- Page\s+\d+\s+---$")

    def is_page_marker(line_text: str) -> bool:
        return bool(page_marker_pattern.match(line_text.strip()))

    combined_lines = []
    i = 0
    n = len(diff)
    while i < n:
        tag = diff[i][:2]
        content = diff[i][2:]

        if tag == '  ':  # unchanged
            if not is_page_marker(content):
                combined_lines.append(content)
            i += 1
            continue

        if tag in ('+ ', '- ', '? '):
            plus_block = []
            minus_block = []
            while i < n and diff[i][:2] in ('+ ', '- ', '? '):
                cur_tag = diff[i][:2]
                cur_content = diff[i][2:]
                if cur_tag == '? ':
                    i += 1
                    continue
                if is_page_marker(cur_content):
                    i += 1
                    continue
                if cur_tag == '+ ':
                    plus_block.append(cur_content)
                elif cur_tag == '- ':
                    minus_block.append(cur_content)
                i += 1
            combined_lines.extend(plus_block)
            combined_lines.extend(minus_block)
            continue

        i += 1

    return "\n".join(combined_lines) + "\n"


# import re
# import asyncio
# import threading
# import time
# import os
# from typing import Optional
# import psutil
# from bs4 import BeautifulSoup
# from selenium import webdriver
# from selenium.webdriver.chrome.options import Options
# from progpt_orm.apps.db_models.models import (
#     ProjectsDatachunkprocess as DataChunkProcess,
#     ProjectsDatasource as DataSource,
# )
# from crawl4ai import AsyncWebCrawler
# from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig


# class Crawl4AIClient:
#     _instance: Optional["Crawl4AIClient"] = None

#     def __init__(self):
#         # 1) Create a brand-new loop and run it forever in its own thread
#         self.loop = asyncio.new_event_loop()
#         self._thread = threading.Thread(target=self.loop.run_forever, daemon=True)
#         self._thread.start()

#         # 2) Configure and start the crawler exactly once
#         cfg = BrowserConfig(
#             headless=True,
#             verbose=False,
#             extra_args=[
#                 "--no-sandbox",
#                 "--disable-setuid-sandbox",
#                 "--disable-dev-shm-usage",
#             ],
#         )
#         start_coro = AsyncWebCrawler(config=cfg).start()
#         # schedule start() on the background loop and wait for it
#         crawler_future = asyncio.run_coroutine_threadsafe(start_coro, self.loop)
#         self.crawler = crawler_future.result()

#     @classmethod
#     def get_instance(cls) -> "Crawl4AIClient":
#         if cls._instance is None:
#             cls._instance = Crawl4AIClient()
#         return cls._instance

#     def crawl(self, url: str) -> str:
#         """
#         Run an async crawl on the background loop, return cleaned HTML.
#         """
#         try:
#             run_cfg = CrawlerRunConfig(wait_until="networkidle", page_timeout=60000)
#             coro = self.crawler.arun(url=url, config=run_cfg)
#             result = asyncio.run_coroutine_threadsafe(coro, self.loop).result()
#             if not result.success:
#                 raise
#             return result.cleaned_html
#         except Exception:
#             run_cfg_e = CrawlerRunConfig(wait_until="domcontentloaded", page_timeout=240000)
#             coro_e = self.crawler.arun(url=url, config=run_cfg_e)
#             result = asyncio.run_coroutine_threadsafe(coro_e, self.loop).result()
#             if not result.success:
#                 raise RuntimeError(f"Crawl failed ({result.status_code}):", result.error_message)
#             return result.cleaned_html

#     def shutdown(self):
#         """
#         Stop the crawler and the background loop.
#         """
#         stop_coro = self.crawler.stop()
#         asyncio.run_coroutine_threadsafe(stop_coro, self.loop).result()
#         self.loop.call_soon_threadsafe(self.loop.stop)
#         self._thread.join()
#         self.loop.close()

#     def kill_orphans(worker_pids: set[int]):
#         for proc in psutil.process_iter(['pid', 'ppid', 'cmdline']):
#             cmd = " ".join(proc.info.get('cmdline', []))
#             if 'chrome' in cmd and '--remote-debugging-port' in cmd:
#                 if proc.pid not in worker_pids:
#                     proc.kill()


def check_valid_url(url):
    """
    Checks whether the given URL returns a valid (non-404) response.
    Uses verify=False to bypass SSL certificate verification.
    Returns True if the URL is valid, False if it returns a 404 or an error occurs.
    """
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        response = requests.head(url, allow_redirects=True, timeout=10, verify=False, headers=headers)
        if response.status_code >= 400:
            response = requests.get(url, allow_redirects=True, stream=True, timeout=10, verify=False, headers=headers)
            print("GET →", response.status_code)
        return 200 <= response.status_code < 400
    except Exception:
        return False


from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync


def send_crawl_status_to_channel_layer(project_id, ds_id):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(f"project_crawl_status_{project_id}", {"type": "notify.crawl.status.update", "ds_id": ds_id})


# def create_driver():
#     """Creates and returns a new headless Selenium Chrome driver instance."""
#     chrome_options = Options()
#     chrome_options.add_argument("--headless")
#     chrome_options.add_argument("--no-sandbox")
#     chrome_options.add_argument("--disable-dev-shm-usage")
#     chrome_options.add_argument("--disable-gpu")
#     return webdriver.Chrome(options=chrome_options)


# def mark_ready(data_source_instance, limit_of_suburls):
#     """
#     Mark crawled processes as ready up to the limit, skip the rest
#     """
#     allowed_pages = int(limit_of_suburls)

#     # Get all crawled processes ordered by creation time (BFS order)
#     process_instances = DataChunkProcess.objects.filter(
#         data_source=data_source_instance,
#         status=DataChunkProcess.CRAWLED
#     ).order_by('created_at')

#     ready_count = 0
#     skipped_count = 0

#     # Mark first 'allowed_pages' as READY, rest as SKIPPED
#     for index, instance in enumerate(process_instances):
#         if index <= allowed_pages:
#             instance.status = DataChunkProcess.READY
#             ready_count += 1
#         else:
#             instance.status = DataChunkProcess.SKIPPED
#             skipped_count += 1
#         instance.save()

#     print(f"BFS Result: {ready_count} URLs marked as READY, {skipped_count} URLs marked as SKIPPED")


# def delete_all_chunk_processes(data_source_instance):
#     process_instances = DataChunkProcess.objects.filter(data_source=data_source_instance)
#     process_instances.delete()


# def normalize_domain(hostname: str) -> str:
#     """Strips leading www. and lowercase"""
#     if hostname is None:
#         return ""
#     hostname = hostname.lower()
#     return hostname[4:] if hostname.startswith("www.") else hostname


PAREN_SEGMENT = re.compile(r'^\(.*\)$')


def sanitize_url(url: str) -> str:
    """
    1) Break the path into segments and drop any that are pure "(…)" tokens.
    2) Re-join and percent-encode the path (leaving "/" intact).
    3) Percent-encode the query (keeping "=&?" intact).
    """
    parts = urlsplit(url)
    segs = parts.path.split('/')
    segs = [s for s in segs if not PAREN_SEGMENT.match(s)]
    path = '/' + '/'.join(filter(None, segs))
    safe_path = quote(path, safe="/")
    safe_query = quote(parts.query, safe="=&?")
    return urlunsplit((parts.scheme, parts.netloc, safe_path, safe_query, parts.fragment))


# def extract_suburls(html_data: str, base_url: str) -> list[str]:
#     """
#     Extract same-domain URLs from <a> and <iframe> tags in the given HTML.
#     """
#     if not html_data:
#         return []

#     print(base_url)
#     soup = BeautifulSoup(html_data, "html.parser")
#     base_domain = urlparse(base_url).netloc.lower()
#     discovered: list[str] = []

#     # <a href>
#     for tag in soup.find_all("a", href=True):
#         href = tag["href"].strip()
#         if href.startswith(("#", "mailto:", "javascript:")):
#             continue
#         absolute = urljoin(base_url, href)
#         if urlparse(absolute).netloc.lower() == base_domain:
#             if absolute not in discovered:
#                 discovered.append(absolute)

#     # <iframe src>
#     for tag in soup.find_all("iframe", src=True):
#         src = tag["src"].strip()
#         absolute = urljoin(base_url, src)
#         if urlparse(absolute).netloc.lower() == base_domain:
#             if absolute not in discovered:
#                 discovered.append(absolute)

#     return discovered


# def remove_spaces(text):
#     # Remove unnecessary spaces
#     cleaned_text = re.sub(r'\s+', ' ', text)
#     return cleaned_text.strip()


# def extract_suburls(html_data: str, base_url: str) -> list[str]:
#     """
#     Extract same-domain URLs from <a> and <iframe> tags in the given HTML.
#     """
#     if not html_data:
#         return []

#     print(base_url)
#     soup = BeautifulSoup(html_data, "html.parser")
#     base_domain = urlparse(base_url).netloc.lower()
#     discovered: list[str] = []

#     # <a href>
#     for tag in soup.find_all("a", href=True):
#         href = tag["href"].strip()
#         if href.startswith(("#", "mailto:", "javascript:")):
#             continue
#         absolute = urljoin(base_url, href)
#         if urlparse(absolute).netloc.lower() == base_domain:
#             if absolute not in discovered:
#                 discovered.append(absolute)

#     # <iframe src>
#     for tag in soup.find_all("iframe", src=True):
#         src = tag["src"].strip()
#         absolute = urljoin(base_url, src)
#         if urlparse(absolute).netloc.lower() == base_domain:
#             if absolute not in discovered:
#                 discovered.append(absolute)

#     return discovered


# def remove_spaces(text):
#     # Remove unnecessary spaces
#     cleaned_text = re.sub(r'\s+', ' ', text)
#     return cleaned_text.strip()
