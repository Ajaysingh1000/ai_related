from django.conf import settings
from enum import Enum


PLAN_DATA = {
    'Free': {'time': '', 'button': 'Try For 30 Days'},
    'Standard': {'time': '/month', 'button': 'Select Plan'},
    'Premium': {'time': '/month', 'button': 'Select Plan'},
    'Custom': {'time': '', 'button': 'Contact Us'},
}


KEY_OBJ = {
    'Free': settings.FREE_PLAN,
    'Standard': settings.STANDARD_PLAN,
    'Premium': settings.PREMIUM_PLAN,
}

FILE_TYPES = [
    'pdf',
    'docx',
    'doc',
    'xlsx',
    'csv',
    'xls',
    'jpeg',
    'jpg',
    'png',
    'gif',
    'txt',
    'ppt',
    'pptx',
]


class CrawlingState(Enum):
    CRAWLING = 'crawled'
    RECRAWLING = 'recrawled'


MAX_FILE_SIZE = 100 * 1024 * 1024

FILE_EXTENSIONS_SUPPORTED = ['png', 'jpg', 'jpeg', 'pdf', 'docx', 'doc', 'xlsx', 'csv', 'xls', 'gif', 'txt', 'ppt', 'pptx']

GOOGLE_API_KEY = 'AIzaSyCLsg5bwOW5iaMxT1QhyHjeh_pxr9MxwPU'
