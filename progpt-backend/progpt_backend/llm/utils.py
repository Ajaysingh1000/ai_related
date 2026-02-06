from . import (
    BeautifulSoup,
    urlparse,
    urljoin,
    urlsplit,
    urlunsplit,
    quote,
    psutil,
    threading,
    Optional,
    os,
    tiktoken,
    re,
    json,
    shutil,
    OpenAIEmbeddings,
    AzureOpenAIEmbeddings,
    convert_from_path,
    Document,
    Options,
    webdriver,
    requests,
    time,
    AsyncWebCrawler,
    CrawlerRunConfig,
    asyncio,
    BrowserConfig,
)

import traceback
from django.conf import settings

from projects.models import DataSource, DataChunkProcess
from progpt_backend.aws import S3
from .const import OPENAI_TOKENIZER_MODEL, pytesseract


s3_instance = S3()


def embedding_object(model_id):
    if model_id // 10 == 1:
        embedding = OpenAIEmbeddings(
            model="text-embedding-ada-002",
            api_key=settings.OPENAI_API_KEY,
        )
    elif model_id // 10 == 2:
        embedding = AzureOpenAIEmbeddings(
            model="text-embedding-3-small",
            api_key=settings.AZURE_API_KEY,
            api_version="2024-08-01-preview",
            azure_endpoint=settings.AZURE_ENDPOINT,
        )
    # embedding = OpenAIEmbeddings(
    #     model="text-embedding-ada-002",
    #     api_key=settings.OPENAI_API_KEY,
    # )
    return embedding


def tokenize_and_count(texts):
    encoding = tiktoken.get_encoding(OPENAI_TOKENIZER_MODEL)
    total_tokens_local = 0
    for text_chunk in texts:
        if isinstance(text_chunk, str):
            tokens = encoding.encode(text_chunk)
            total_tokens_local += len(tokens)
    return total_tokens_local


def remove_spaces(text):
    # Remove unnecessary spaces
    cleaned_text = re.sub(r'\s+', ' ', text)
    return cleaned_text.strip()


def pdf_to_text(pdf_path):
    try:
        # Convert PDF to images
        print('-- pdf to text => starting pdf to text')
        images = convert_from_path(pdf_path)
        print(f'-- pdf to text => converted to pdf to text, \n path => {pdf_path}')
        # Extract text from each image
        full_text = ''
        for page_num, image in enumerate(images, start=1):
            # Use Tesseract to OCR the image
            try:
                print(f'-- page number => 🗒️🗒️ 🗒️🗒️ 🗒️🗒️ {page_num}')
                page_text = pytesseract.image_to_string(image)

                print(f'TEXT: content of page {page_num} => {len(page_text)}')
                full_text += '\n-------\n' + page_text
            except Exception as e:
                print(f'error in loop: => {e}')
        print(f'-- pdf to text => text extracted \n text:: {len(full_text)}')
        return full_text
    except Exception as e:
        print(f"Error converting PDF to text Error:{e}, \n {traceback.format_exc()}")
        raise Exception('Error converting PDF to text')


def get_datasource_instance_path(data_source_instance):
    return os.path.join(settings.MEDIA_ROOT, str(data_source_instance.project.id), str(data_source_instance.name))


def get_datasource_chunk_path(data_source_instance: DataSource, filename: str):
    return os.path.join(
        settings.MEDIA_ROOT,
        str(data_source_instance.project.id),
        str(data_source_instance.pk),
        filename,
    )


def get_datasource_dir_path(data_source_instance):
    return os.path.join(settings.MEDIA_ROOT, str(data_source_instance.project.id), str(data_source_instance.pk))


def get_project_dir_path(data_source_instance):
    return os.path.join(settings.MEDIA_ROOT, str(data_source_instance.project.id))


def cleanup(chunk_instances: list[DataChunkProcess], data_source_instance: DataSource):
    try:
        if data_source_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
            chunk_instances.delete()
            data_instance_path = get_datasource_instance_path(data_source_instance)
            data_instance_dir = get_datasource_dir_path(data_source_instance)
            os.remove(data_instance_path)
            shutil.rmtree(data_instance_dir)
    except Exception:
        pass


def get_file_extension(file_path):
    _, file_extension = os.path.splitext(file_path)
    return file_extension.lower()


def get_inset_path(file_path, data_source_id):
    path = '/'.join(file_path.split('/')[:-1])
    return os.path.join(path, str(data_source_id))


def destructure_loaded_texts(document_texts):
    try:
        parsed_text = []
        for document in document_texts:
            parsed_text.append({'metadata': document.metadata, 'page_content': document.page_content})
        return json.dumps(parsed_text)
    except Exception:
        print(f'-- destructure loaded texts => failed, \n {traceback.format_exc()}')
        return json.dumps(document_texts)


def documentize_texts(jsonified_data):
    documentified = []
    for document in json.loads(jsonified_data):
        documentified.append(Document(**document))
    return documentified


def create_data_source_dir(data_instance: DataSource):
    project_media_dir = os.path.join(settings.MEDIA_ROOT, str(data_instance.project.id))
    data_source_dir = os.path.join(project_media_dir, str(data_instance.pk))
    os.makedirs(data_source_dir, exist_ok=True)
    return data_source_dir


def write_file_to_destination(file_path, binary_file):
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, 'wb') as destination:
        for chunk in iter(lambda: binary_file['Body'].read(1024), b''):
            destination.write(chunk)


def download_file(data_instance):
    binary_file = s3_instance.get_obj_from_s3(data_instance, 'projects')
    file_path = get_datasource_instance_path(data_instance)
    write_file_to_destination(file_path=file_path, binary_file=binary_file)
    return file_path


class Crawl4AIClient:
    _instance: Optional["Crawl4AIClient"] = None

    def __init__(self):
        # 1) Create a brand-new loop and run it forever in its own thread
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self._thread.start()

        # 2) Configure and start the crawler exactly once
        cfg = BrowserConfig(
            headless=True,
            verbose=False,
            extra_args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        start_coro = AsyncWebCrawler(config=cfg).start()
        # schedule start() on the background loop and wait for it
        crawler_future = asyncio.run_coroutine_threadsafe(start_coro, self.loop)
        self.crawler = crawler_future.result()

    @classmethod
    def get_instance(cls) -> "Crawl4AIClient":
        if cls._instance is None:
            cls._instance = Crawl4AIClient()
        return cls._instance

    def crawl(self, url: str) -> str:
        """
        Run an async crawl on the background loop, return cleaned HTML.
        """
        try:
            run_cfg = CrawlerRunConfig(wait_until="networkidle", page_timeout=60000)
            coro = self.crawler.arun(url=url, config=run_cfg)
            result = asyncio.run_coroutine_threadsafe(coro, self.loop).result()
            if not result.success:
                raise
            return result.cleaned_html
        except Exception:
            run_cfg_e = CrawlerRunConfig(wait_until="domcontentloaded", page_timeout=240000)
            coro_e = self.crawler.arun(url=url, config=run_cfg_e)
            result = asyncio.run_coroutine_threadsafe(coro_e, self.loop).result()
            if not result.success:
                raise RuntimeError(f"Crawl failed ({result.status_code}):", result.error_message)
            return result.cleaned_html

    def shutdown(self):
        """
        Stop the crawler and the background loop.
        """
        stop_coro = self.crawler.stop()
        asyncio.run_coroutine_threadsafe(stop_coro, self.loop).result()
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join()
        self.loop.close()

    def kill_orphans(worker_pids: set[int]):
        for proc in psutil.process_iter(['pid', 'ppid', 'cmdline']):
            cmd = " ".join(proc.info.get('cmdline', []))
            if 'chrome' in cmd and '--remote-debugging-port' in cmd:
                if proc.pid not in worker_pids:
                    proc.kill()


def check_valid_url(url):
    """
    Checks whether the given URL returns a valid (non-404) response.
    Uses verify=False to bypass SSL certificate verification.
    Returns True if the URL is valid, False if it returns a 404 or an error occurs.
    """
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        response = requests.head(url, allow_redirects=True, timeout=10, verify=False, headers=headers)
        print("HEAD →", response.status_code)
        if response.status_code >= 400:
            response = requests.get(url, allow_redirects=True, stream=True, timeout=10, verify=False, headers=headers)
            print("GET →", response.status_code)
        return 200 <= response.status_code < 400
    except Exception:
        return False


def wait(seconds: int, minutes: int = 0):
    if seconds:
        return time.sleep(seconds)
    if minutes:
        return time.sleep(minutes * 60)


def create_driver():
    """Creates and returns a new headless Selenium Chrome driver instance."""
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    return webdriver.Chrome(options=chrome_options)


def mark_ready(data_source_instance, limit_of_suburls):
    process_instances = DataChunkProcess.objects.filter(data_source=data_source_instance, status=DataChunkProcess.CRAWLED).order_by('updated_at')
    for index, instance in enumerate(process_instances):
        if index >= int(limit_of_suburls):
            instance.status = DataChunkProcess.SKIPPED
            instance.save()
        else:
            instance.status = DataChunkProcess.READY
            instance.save()


def delete_all_chunk_processes(data_source_instance):
    process_instances = DataChunkProcess.objects.filter(data_source=data_source_instance)
    process_instances.delete()


def normalize_domain(hostname: str) -> str:
    """Strips leading www. and lowercase"""
    if hostname is None:
        return ""
    hostname = hostname.lower()
    return hostname[4:] if hostname.startswith("www.") else hostname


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


def extract_suburls(html_data: str, base_url: str) -> list[str]:
    """
    Extract same-domain URLs from <a> and <iframe> tags in the given HTML.
    """
    if not html_data:
        return []

    print(base_url)
    soup = BeautifulSoup(html_data, "html.parser")
    base_domain = urlparse(base_url).netloc.lower()
    discovered: list[str] = []

    # <a href>
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if href.startswith(("#", "mailto:", "javascript:")):
            continue
        absolute = urljoin(base_url, href)
        if urlparse(absolute).netloc.lower() == base_domain:
            if absolute not in discovered:
                discovered.append(absolute)

    # <iframe src>
    for tag in soup.find_all("iframe", src=True):
        src = tag["src"].strip()
        absolute = urljoin(base_url, src)
        if urlparse(absolute).netloc.lower() == base_domain:
            if absolute not in discovered:
                discovered.append(absolute)

    return discovered


def summarize_documents(documents, llm):
    """
    Summarize the first 5 documents using an AzureChatOpenAI instance.

    Args:
        documents (List[Document]): List of LangChain Document objects.
        llm (AzureChatOpenAI): An instance of AzureChatOpenAI.

    Returns:
        str: A 5-line summary of the content.
    """
    # Combine first 5 documents' content
    text_data = "\n".join([doc.page_content for doc in documents[:5]])

    # Prompt
    prompt = f"""
    Summarize the following content in exactly 5 lines:

    {text_data}
    """

    # Call the LLM and return the summary
    response = llm.invoke(prompt)
    return response.content.strip()
