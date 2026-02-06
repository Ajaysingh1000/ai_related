import os
import asyncio
import tempfile
import json
import re
import traceback
from collections import deque
from urllib.parse import urlparse, urljoin
from typing import List, Set, Deque, Tuple, Optional

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, BrowserConfig
from langchain.document_loaders import TextLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from bs4 import BeautifulSoup
import django
from django.utils import timezone
from dotenv import load_dotenv
from django.db import transaction
from django.db.models import Q
from asgiref.sync import sync_to_async

from utils import check_valid_url, sanitize_url

load_dotenv()
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")
TIMEOUT_BUFFER = int(os.environ.get("TIMEOUT_BUFFER", 30000))
MAX_CRAWL_DEPTH = int(os.environ.get("MAX_CRAWL_DEPTH", 5))
# Setup Django before importing models
django.setup()

from progpt_backend.apps.db_models.models import (
    ProjectsDatasource as DataSource,
    ProjectsDatachunkprocess as DataChunkProcess,
    AccountsPlansandfeature as Plansandfeature,
    AccountsFeatureaccess as FeatureAccess,
)

try:
    import psutil

    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


async def handler(data_src_instance: DataSource, context):
    """
    Main entry point for the web URL handler.
    Called by SQSMessageProcessor in app.py.
    """
    await WebUrlProcessor(data_src_instance).run(context)


class WebUrlProcessor:
    def __init__(self, data_src_instance: DataSource):
        self.data_src = data_src_instance
        self.crawl_run_config = CrawlerRunConfig(wait_until="domcontentloaded", page_timeout=240000, semaphore_count=3)
        self.should_crawl_sub_urls = data_src_instance.is_fetch_attachments_enabled
        self.crawler: Optional[AsyncWebCrawler] = None
        self.visited_urls: Set[str] = set()
        self.chunks_to_update: List[DataChunkProcess] = []
        self.chunks_to_create: List[DataChunkProcess] = []
        self.allowed_suburls: int = 0
        self.url_queue: Deque[Tuple[str, int]] = deque()  # (url, depth)
        self.base_domain: str = ""
        self.max_depth = MAX_CRAWL_DEPTH

    async def _get_crawler(self) -> AsyncWebCrawler:
        """Create new crawler instance with resource monitoring"""
        if self.crawler and await self._is_crawler_healthy():
            return self.crawler

        if self.crawler:
            try:
                await self.crawler.close()
            except Exception:
                pass

        cfg = BrowserConfig(
            headless=True,
            verbose=False,
            extra_args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--single-process', '--disable-image'],
        )
        self.crawler = AsyncWebCrawler(config=cfg)
        return self.crawler

    async def _is_crawler_healthy(self) -> bool:
        try:
            if not self.crawler.browser.contexts:
                return False

            context = self.crawler.browser.contexts[0]
            if not context.pages:
                # Create a new page if none exists
                page = await context.new_page()
                await page.close()
                return True

            await context.pages[0].title()
            return True
        except Exception:
            return False

    async def _initialize_state(self):
        """Initialize crawl state and settings"""
        # Get allowed suburls from feature access
        self.allowed_suburls = await sync_to_async(lambda: FeatureAccess.objects.get(profile_user__user=self.data_src.user).allowed_no_of_suburls)()
        base_url = sanitize_url(self.data_src.data_url)
        self.base_domain = urlparse(base_url).netloc.lower()
        # Get all chunks for this data source
        existing_chunks = await sync_to_async(list)(DataChunkProcess.objects.filter(data_source=self.data_src))

        for chunk in existing_chunks:
            if chunk.status in {DataChunkProcess.READY, DataChunkProcess.OK}:
                self.visited_urls.add(chunk.data_url)
            elif chunk.status in {DataChunkProcess.PENDING, DataChunkProcess.ERROR, DataChunkProcess.IN_PROGRESS}:
                self.url_queue.append((chunk.data_url, 0))
            else:
                print(f"⚠️ {self.data_src.id} | Skipping unexpected chunk status: {chunk.status} | URL: {chunk.data_url}")
        if len(self.visited_urls) >= int(self.allowed_suburls):
            print(f"⚠️ {self.data_src.id} | Reached sub-url limit ({self.allowed_suburls}). Skipping crawling.")
            return
        # existing_urls = [chunk.data_url for chunk in existing_chunks]
        # self.visited_urls.update(existing_urls)

        # Set base domain for same-domain crawling

    async def _process_url(self, url: str, depth: int):
        """Process a single URL at the given depth"""
        chunk = await self._get_or_create_chunk(url)

        if chunk.status == DataChunkProcess.READY:
            print(f"⏩ {self.data_src.id} | Already processed | URL: {url}")
            return

        # if not await sync_to_async(check_valid_url)(url):
        #     chunk.status = DataChunkProcess.SKIPPED
        #     chunk.error = "URL validation failed before crawling."
        #     chunk.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
        #     self.chunks_to_update.append(chunk)
        #     await sync_to_async(self._save_progress_sync)()
        #     return
        file_extensions = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar', '.jpg')
        if url.lower().endswith(file_extensions):
            chunk.status = DataChunkProcess.SKIPPED
            chunk.error = "URL validation failed before crawling(PDF/Doc etc)"
            chunk.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
            self.chunks_to_update.append(chunk)
            await sync_to_async(self._save_progress_sync)()
            return
        try:
            crawler = await self._get_crawler()

            # Memory monitoring
            start_mem = psutil.Process().memory_info().rss if HAS_PSUTIL else 0
            for attempt in range(2):
                result = await crawler.arun(url=url, config=self.crawl_run_config)
                if result.success or attempt == 1:
                    break
                await asyncio.sleep(1)

            if HAS_PSUTIL:
                end_mem = psutil.Process().memory_info().rss

            if not result.success:
                chunk.status = DataChunkProcess.ERROR
                chunk.error = f"Crawl failed: The URL may be invalid or unreachable"
                chunk.website_response_status = str(result.status_code or 0)
                print(f"❌ {self.data_src.id} | Crawl failed | URL: {url} | Status: {result.status_code}")
                return

            html_content = result.cleaned_html
            discovered_urls = self.extract_suburls(html_content, url)
            chunk.status = DataChunkProcess.READY
            chunk.website_response_status = str(result.status_code or 0)
            chunk.result_data = await self.html_data_parsing(html_content, chunk)
            chunk.sub_urls = discovered_urls
            self.visited_urls.add(url)

            # Extract and process sub-urls if enabled and within limits
            # if self.data_src.type == DataSource.SiteMap:
            #     self.should_crawl_sub_urls = True
            if self.should_crawl_sub_urls and depth < self.max_depth:
                await self._enqueue_suburls(discovered_urls, depth + 1)

        except Exception as e:
            print(f"❌ {self.data_src.id} | URL processing failed | URL: {url} | Error: {str(e)}")
            chunk.status = DataChunkProcess.ERROR
            chunk.error = f"Processing error:The URL may be invalid or unreachable"
            chunk.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
        finally:
            self.chunks_to_update.append(chunk)

    async def _enqueue_suburls(self, discovered_urls: List[str], depth: int):
        """Add discovered URLs to the queue for BFS processing"""
        new_urls = 0
        for url in discovered_urls:

            if url in self.visited_urls:
                continue

            parsed_url = urlparse(url)
            if parsed_url.netloc.lower() != self.base_domain:
                continue

            # Create chunk if doesn't exist
            # if not await sync_to_async(DataChunkProcess.objects.filter(
            #     data_source=self.data_src,
            #     data_url=url
            # ).exists)():
            #     self.chunks_to_create.append(DataChunkProcess(
            #         data_source=self.data_src,
            #         data_url=url,
            #         name=url,
            #         status=DataChunkProcess.PENDING
            #     ))
            self.url_queue.append((url, depth))
            new_urls += 1

        if new_urls:
            print(f"🔍 {self.data_src.id} | Discovered {new_urls} new URLs at depth {depth}")

    async def _get_or_create_chunk(self, url: str) -> DataChunkProcess:
        """Get or create a data chunk for the URL"""
        existing = await sync_to_async(DataChunkProcess.objects.filter(data_source=self.data_src, data_url=url).first)()

        if existing:
            return existing

        # Create new chunk if doesn't exist
        new_chunk = DataChunkProcess(data_source=self.data_src, data_url=url, name=url, status=DataChunkProcess.PENDING)
        self.chunks_to_create.append(new_chunk)
        return new_chunk

    async def run(self, context: object = None):
        """Main processing loop with BFS crawling"""
        await self._initialize_state()
        print(f"ℹ️ {self.data_src.id} | Starting crawl | Allowed sub-urls: {self.allowed_suburls} | Crawl sub-urls: {'Yes' if self.should_crawl_sub_urls else 'No'}")

        crawled_limit_reached = False
        try:

            while self.url_queue:
                # Check timeout if running in Lambda context
                if context and context.get_remaining_time_in_millis() < TIMEOUT_BUFFER:
                    print(f"⚠️ {self.data_src.id} | Nearing timeout. Stopping crawl.")
                    # timeout_reached = True
                    return "TIME_OUT"
                if len(self.visited_urls) >= int(self.allowed_suburls):
                    crawled_limit_reached = True
                    print(f"⚠️ {self.data_src.id} | Reached sub-url limit ({self.allowed_suburls}). Stopping crawl.")
                    return "SUB_URL_LIMIT_REACHED"
                # Process next URL in BFS order
                url, depth = self.url_queue.popleft()
                await self._process_url(url, depth)

                # Save progress periodically
                await self._save_progress()
        finally:
            # Mark remaining pending chunks as skipped
            await self._mark_remaining_skipped(crawled_limit_reached)
            # pass

            # Cleanup resources
            if self.crawler:
                try:
                    await self.crawler.close()
                except Exception as e:
                    print(f"⚠️ {self.data_src.id} | Browser close warning: {e}")

    async def _mark_remaining_skipped(self, crawled_limit_reached):
        """Mark all pending chunks as skipped"""

        @sync_to_async
        def _mark_skipped_sync():
            with transaction.atomic():
                # Save current progress first
                self._save_progress_sync()

                # Mark remaining pending chunks
                if crawled_limit_reached:
                    remaining = DataChunkProcess.objects.filter(data_source=self.data_src, status=DataChunkProcess.PENDING)
                    count = remaining.update(status=DataChunkProcess.SKIPPED, error="Skipped due to crawl limit reached")
                    if count:
                        print(f"⏩ {self.data_src.id} | Marked {count} pending chunks as skipped")

        await _mark_skipped_sync()

    def _save_progress_sync(self):
        """Synchronous progress saving with bulk operations"""
        try:
            with transaction.atomic():
                if len(self.chunks_to_create):
                    DataChunkProcess.objects.bulk_create(self.chunks_to_create, ignore_conflicts=True)
                    print(f"💾 {self.data_src.id} | Created {len(self.chunks_to_create)} new chunks")
                    self.chunks_to_create = []
                if len(self.chunks_to_update):
                    update_fields = ['status', 'error', 'result_data', 'sub_urls', 'website_response_status']
                    valid_chunks = [chunk for chunk in self.chunks_to_update if chunk.pk]
                    if valid_chunks:
                        DataChunkProcess.objects.bulk_update(valid_chunks, update_fields)
                        print(f"🔄 {self.data_src.id} | Updated {len(valid_chunks)} chunks")
                    else:
                        print("⚠️ Skipped bulk_update — no valid chunks with primary keys.")
                    self.chunks_to_update = []
        except Exception as e:
            print(f"❌ {self.data_src.id} | Failed to save progress: {e}")

    async def _save_progress(self):
        """Save processing progress to database"""
        await sync_to_async(self._save_progress_sync)()

    def extract_suburls(self, html_data: str, base_url: str) -> List[str]:
        """Extract same-domain URLs with BFS priority sorting"""
        if not html_data:
            return []

        soup = BeautifulSoup(html_data, "html.parser")
        discovered = set()

        # Prioritize main content links
        for container in ['main', 'article', 'section', 'div']:
            for elem in soup.find_all(container):
                for link in elem.find_all('a', href=True):
                    self._add_valid_url(discovered, link['href'], base_url)

        # Add remaining links
        for link in soup.find_all('a', href=True):
            self._add_valid_url(discovered, link['href'], base_url)

        for iframe in soup.find_all('iframe', src=True):
            self._add_valid_url(discovered, iframe['src'], base_url)

        return list(discovered)

    def _add_valid_url(self, discovered: set, href: str, base_url: str):
        """Add valid URL to discovered set after validation"""
        href = href.strip()
        if href.startswith(('#', 'mailto:', 'javascript:', 'tel:')):
            return

        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        if not parsed.scheme or not parsed.netloc:
            return

        if parsed.netloc.lower() == self.base_domain:
            discovered.add(absolute)

    async def html_data_parsing(self, html_data: str, chunk: DataChunkProcess) -> str:
        """Process HTML content into structured text chunks"""
        try:
            # Create temp directory for processing
            target_directory = f"/tmp/chunk_{chunk.id}"
            os.makedirs(target_directory, exist_ok=True)

            # Write HTML to temp file
            with tempfile.NamedTemporaryFile(delete=False, mode='w+', encoding='utf-8', suffix='.txt', dir=target_directory) as temp_file:
                temp_file.write(html_data)
                temp_file_path = temp_file.name

            documents = []
            try:
                # Load and process text
                loader = TextLoader(temp_file_path)
                documents = loader.load()

                for doc in documents:
                    if doc.page_content:
                        # Clean content
                        text = doc.page_content.replace("\x00", "")
                        text = re.sub(r"\s+", " ", text).strip()
                        doc.page_content = "".join(c for c in text if c.isprintable())
                    doc.metadata['data_source_id'] = str(self.data_src.id)
                    doc.metadata['source'] = str(chunk.data_url)

            except Exception as e:
                print(f'❌ {self.data_src.id} | Text processing error: {e}')

            # Split into chunks
            text_splitter = RecursiveCharacterTextSplitter(chunk_size=3000, chunk_overlap=50)
            documents = text_splitter.split_documents(documents=documents)

            # Format for storage
            parsed_text = []
            for document in documents:
                parsed_text.append({'metadata': document.metadata, 'page_content': document.page_content})

            return json.dumps(parsed_text)

        except Exception as e:
            print(f'❌ {self.data_src.id} | Error in html_data_parsing: {str(e)}')
            traceback.print_exc()
            raise e
        finally:
            # Cleanup temp files
            try:
                if os.path.exists(temp_file_path):
                    os.remove(temp_file_path)
                if os.path.exists(target_directory):
                    os.rmdir(target_directory)
            except Exception:
                pass
