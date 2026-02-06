import time
import threading
from urllib.parse import urljoin, urlparse
from queue import Queue, Empty

import requests
import urllib3
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup

from projects.models import DataSource, DataChunkProcess
from .processing import DataProcessing
from .utils import destructure_loaded_texts, wait

# Disable SSL warnings (for testing purposes only)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class Crawler:
    def __init__(self, data_source_instance: DataSource, num_workers=4, limit=None, sitemap=False, sitemap_urls=[]):
        self.base_url = data_source_instance.data_url
        self.num_workers = num_workers
        self.visited = {}  # Dictionary: URL -> status string
        self.queue = Queue()
        self.queue.put(data_source_instance.data_url)
        self.lock = threading.Lock()
        self.data_source_instance = data_source_instance
        self.include_suburls = data_source_instance.is_fetch_attachments_enabled
        self.limit = limit
        self.sitemap = sitemap
        self.sitemap_urls = sitemap_urls

        parsed_base = urlparse(data_source_instance.data_url)
        self.base_netloc = parsed_base.netloc

        # File extensions that indicate file links (won't be crawled further)
        self.file_extensions = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.zip', '.rar', '.jpg')

    def is_valid_url(self, url):
        """
        Checks whether the given URL returns a valid (non-404) response.
        Uses verify=False to bypass SSL certificate verification.
        """
        try:
            response = requests.head(url, allow_redirects=True, timeout=10, verify=False)
            if response.status_code == 404:
                return False
            if response.status_code == 405:  # HEAD not allowed; try GET
                response = requests.get(url, stream=True, timeout=10, verify=False)
            return response.status_code != 404
        except Exception:
            return False

    def get_crawled_count(self):
        """Returns the number of successfully crawled pages."""
        with self.lock:
            return sum(1 for status in self.visited.values() if status == "crawled")

    def create_driver(self):
        """Creates and returns a new headless Selenium Chrome driver instance."""
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument("--disable-gpu")
        driver = webdriver.Chrome(options=chrome_options)
        return driver

    def crawl_worker(self):
        """
        Worker function that processes URLs from the shared queue.
        For each URL:
          - Checks validity.
          - If a file link: checks validity and prints a file‑link message (or 404 if invalid).
          - For non‑file URLs:
              * If 404: prints "404:".
              * Otherwise, loads the page with Selenium, prints "Crawled:" and a snippet of data.
          - If include_suburls is True, extracts and enqueues new internal URLs.
        Once the number of successfully crawled pages (status "crawled") reaches self.limit,
        the worker stops processing new URLs.
        """
        driver = self.create_driver()
        while True:
            try:
                current_url = self.queue.get(timeout=5)
            except Empty:
                break

            if self.limit and self.get_crawled_count() >= self.limit:
                self.queue.task_done()
                # Drain the queue so that join() can complete.
                while not self.queue.empty():
                    try:
                        self.queue.get_nowait()
                        self.queue.task_done()
                    except Empty:
                        break
                break

            # Avoid duplicate processing.
            with self.lock:
                if current_url in self.visited:
                    self.queue.task_done()
                    continue
                # Reserve the URL in the visited dictionary.
                self.visited[current_url] = None
                process_instance = DataChunkProcess(
                    name=current_url,
                    data_url=current_url,
                    data_source=self.data_source_instance,
                    status=DataChunkProcess.PENDING,
                )
                process_instance, created = DataChunkProcess.objects.update_or_create(
                    name=current_url,
                    data_url=current_url,
                    defaults={
                        'data_source': self.data_source_instance,
                        'status': DataChunkProcess.PENDING,
                    },
                )

            # --- Handle File Links ---
            if current_url.lower().endswith(self.file_extensions):
                if self.is_valid_url(current_url):
                    print(f"File link (valid): {current_url}")
                    with self.lock:
                        self.visited[current_url] = "file valid"
                        # process_instance.save()
                else:
                    print(f"404: {current_url}")
                    with self.lock:
                        self.visited[current_url] = "file 404"
                        # process_instance.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
                        # process_instance.status = DataChunkProcess.ERROR
                        # process_instance.save()

                process_instance.delete()
                self.queue.task_done()
                continue

            # --- For non-file URLs, check validity ---
            if not self.is_valid_url(current_url):
                print(f"404: {current_url}")
                with self.lock:
                    self.visited[current_url] = "404"
                    process_instance.website_response_status = DataChunkProcess.STATUS_404_NOT_FOUND
                    process_instance.status = DataChunkProcess.ERROR
                    process_instance.save()
                self.queue.task_done()
                continue
            else:
                print(f"Crawled: {current_url}")
                with self.lock:
                    self.visited[current_url] = "crawled"
                # Process the valid page with Selenium.
                try:
                    driver.get(current_url)
                    wait(seconds=2)  # Allow dynamic content to load.
                    html = driver.page_source
                    html_data = current_url

                    process_instance.status = DataChunkProcess.CRAWLED
                    process_instance.website_response_status = DataChunkProcess.STATUS_200_OK
                    texts = DataProcessing.process_url(process_instance=process_instance, html_data=html_data)
                    # texts1 = DataProcessing.process_url(process_instance=process_instance, html_data=html)
                    process_instance.result_data = destructure_loaded_texts(texts)
                    # process_instance.website_html_response = destructure_loaded_texts(texts1)
                    process_instance.save()
                except Exception as e:
                    print(f"Error accessing {current_url}: {e}")
                    self.queue.task_done()
                    continue

                if self.sitemap and len(self.sitemap_urls) <= 0:
                    soup = BeautifulSoup(requests.get(current_url).content, "xml")

                    for count, loc in enumerate(soup.find_all("loc"), start=1):
                        with self.lock:
                            if loc.text not in self.visited and count <= 50:
                                self.queue.put(loc.text)

                elif self.sitemap and len(self.sitemap_urls) > 0:
                    for count, url in enumerate(self.sitemap_urls, start=1):
                        with self.lock:
                            if url not in self.visited and count <= self.limit:
                                self.queue.put(url)

                # Enqueue sub-URLs if allowed and if limit not reached.
                if self.include_suburls:
                    soup = BeautifulSoup(html, "html.parser")
                    for a_tag in soup.find_all("a", href=True):
                        href = a_tag.get("href")
                        new_url = urljoin(current_url, href)
                        parsed_new = urlparse(new_url)

                        # Only consider internal URLs (matching the base domain).
                        if parsed_new.netloc != self.base_netloc:
                            continue

                        with self.lock:
                            if new_url not in self.visited:
                                self.queue.put(new_url)

                self.queue.task_done()
        driver.quit()

    def mark_ok(self):
        process_instances = DataChunkProcess.objects.filter(data_source=self.data_source_instance, status=DataChunkProcess.CRAWLED)
        for instance in process_instances:
            instance.status = DataChunkProcess.OK
            instance.save()

    def crawl(self):
        """Starts the crawling process using multiple worker threads."""
        threads = []
        for _ in range(self.num_workers):
            t = threading.Thread(target=self.crawl_worker)
            t.start()
            threads.append(t)

        self.queue.join()
        for t in threads:
            t.join()
        self.mark_ok()
