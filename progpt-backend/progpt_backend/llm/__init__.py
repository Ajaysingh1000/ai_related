import os
import tiktoken
import re
import json
import shutil
import difflib
import psycopg2
import psutil
import logging
import signal
import sys

from abc import ABC, abstractmethod
from typing import Any, Set, Callable, Tuple, Type, Optional

from langchain_community.document_loaders import (
    LLMSherpaFileLoader,
    CSVLoader,
    UnstructuredPowerPointLoader,
    UnstructuredExcelLoader,
    Docx2txtLoader,
    TextLoader,
    PDFPlumberLoader,
)
from langchain_community.document_loaders.image import UnstructuredImageLoader
from langchain_openai import OpenAIEmbeddings, ChatOpenAI, AzureOpenAIEmbeddings, AzureChatOpenAI


from PyPDF2 import PdfReader, PdfWriter

from pdf2image import convert_from_path


from langchain_community.document_loaders.recursive_url_loader import (
    Document,
)

from langchain.text_splitter import (
    RecursiveCharacterTextSplitter,
    CharacterTextSplitter,
    TokenTextSplitter,
)

from langchain_community.vectorstores.pgvector import PGVector
from datetime import datetime

from enum import Enum

from celery import shared_task

import asyncio
from crawl4ai import AsyncWebCrawler
from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig

import time
import threading
from urllib.parse import urljoin, urlparse
from queue import Queue, Empty

import requests
import urllib3
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import tempfile


from celery.signals import celeryd_init, worker_process_shutdown

# from ratelimit import limits, sleep_and_retry

from requests.utils import requote_uri

from urllib.parse import urlsplit, urlunsplit, quote

from functools import wraps

from celery.exceptions import SoftTimeLimitExceeded

import functools
