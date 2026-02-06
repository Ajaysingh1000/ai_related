import os
import sys
import json
import platform
import pytesseract

from django.conf import settings
from django.contrib.staticfiles import finders
from datetime import timedelta, datetime
from django.utils import timezone
from django.core.management.color import color_style

from projects.const import CrawlingState
from projects.models import EventLog, DataChunkProcess
from accounts.models import OrganizationEventLog
from cryptography.fernet import Fernet

from urllib.parse import urlparse, urlunparse
import re
from rest_framework.response import Response
from accounts.models import Organization
from rest_framework import status

# Create a style instance
style = color_style()


SECRET_KEY = settings.ENCRYPTION_KEY
cipher_suite = Fernet(SECRET_KEY.encode()) if SECRET_KEY else None


def split_name(full_name):
    name_parts = full_name.split()

    first_name = name_parts[0]

    last_name = ' '.join(name_parts[1:])

    return first_name, last_name


def get_response_messages(language='en'):
    messages_file_path = os.path.join(settings.STATICFILES_DIRS[0], f'json/translation/{language}.json')
    check_path_exists = finders.find(messages_file_path)

    if check_path_exists:
        with open(messages_file_path, 'r') as messages_file:
            messages = json.load(messages_file)
    else:
        messages = {}
    return messages


def is_valid_verification_link(token_obj, user):
    if token_obj.created is None:
        return False
    expiration_time = token_obj.created + timedelta(hours=24)
    return expiration_time >= timezone.now() and token_obj.user == user


def abbreviate_number(number):
    number = float(number)  # Convert to float to ensure numeric comparison
    if number >= 1e9:
        abbreviated_number = '{:.1f}B'.format(number / 1e9)
    elif number >= 1e6:
        abbreviated_number = '{:.0f}M'.format(number / 1e6)
    elif number >= 1e3:
        abbreviated_number = '{:.0f}K'.format(number / 1e3)
    else:
        abbreviated_number = str(int(round(number)))

    # Remove '.0' if it's an exact multiple of million or billion
    if abbreviated_number.endswith('.0B') or abbreviated_number.endswith('.0M'):
        abbreviated_number = abbreviated_number[:-2] + abbreviated_number[-1]

    return abbreviated_number


def generate_new_file_name(file_path):
    base_name, extension = os.path.splitext(file_path)
    counter = 1
    new_file_path = f'{base_name}({counter}){extension}'
    while os.path.exists(new_file_path):
        counter += 1
        new_file_path = f'{base_name}({counter}){extension}'
    return new_file_path


def log_event(
    user,
    project,
    event_type,
    message='',
    error=False,
    data_source=None,
):
    event_message = ''

    EventLog.objects.create(
        project=project,
        data_source=data_source,
        event_type=event_type,
        message=message if message != '' else event_message,
        created_at=datetime.now(),
        user=user,
    )


def organization_log_event(organization=None, user=None, event_type='', message=''):
    OrganizationEventLog.objects.create(
        organization=organization,
        event_type=event_type,
        message=message,
        created_at=datetime.now(),
        user=user,
    )


def token_has_expired(created_time):
    expiration_time = timezone.timedelta(hours=settings.TOKEN_EXPIRATION_DURATION)
    return timezone.now() - created_time > expiration_time


def get_configured_pytesseract():
    """Configures and returns pytesseract with the appropriate Tesseract path."""
    tesseract_cmd = settings.TESSERACT_CMD or ('/opt/homebrew/bin/tesseract' if platform.system() == 'Darwin' else '/usr/bin/tesseract')
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    return pytesseract


def encrypt_data(data: str) -> str:
    """Encrypts the given string using Fernet encryption."""
    if not cipher_suite:
        raise ValueError("Encryption key not found in environment variables")
    return cipher_suite.encrypt(data.encode()).decode()


def decrypt_data(encrypted_data: str) -> str:
    """Decrypts the given string using Fernet encryption."""
    if not cipher_suite:
        raise ValueError("Encryption key not found in environment variables")
    return cipher_suite.decrypt(encrypted_data.encode()).decode()


def log(message):
    sys.stdout.write(style.SUCCESS(message))


def confluence_dataChunk_creation(data_src, configuration, **kwargs):
    try:
        from progpt_backend.llm.embeddings import delete_embeddings

        config = {
            'confluence_url': encrypt_data(configuration.get('confluence_url')),
            'username': encrypt_data(configuration.get('username')),
            'api_key': encrypt_data(configuration.get('api_key')),
            'space_key': configuration.get('space_key'),
        }
        is_recrawling = kwargs.pop("is_recrawling", False)
        if is_recrawling:
            delete_embeddings(data_src)
            DataChunkProcess.objects.filter(
                data_source=data_src,
            ).delete()

        data_chunk, _ = DataChunkProcess.objects.get_or_create(name=f"{data_src.name} - {data_src.type}", data_source=data_src, confluence_config=config)
        return data_chunk
    except Exception as e:
        raise e


def generate_new_file_drive_name(file_name, project_id, media_root="media"):
    """
    Checks for existing files in media/<project_id>/ and returns a unique file name.
    """
    base, ext = os.path.splitext(file_name)
    new_file_name = file_name
    counter = 1

    target_dir = os.path.abspath(os.path.join(media_root, str(project_id)))
    final_target_dir = f"{target_dir}/"
    if not os.path.exists(final_target_dir):
        os.makedirs(final_target_dir, exist_ok=True)

    existing_files = os.listdir(final_target_dir)

    while new_file_name in existing_files:
        new_file_name = f"{base}({counter}){ext}"
        counter += 1
    return new_file_name


def get_urls_subdomain(url):
    """
    Extracts subdomain from URL based on CONVERSATION_FRONTEND_URL pattern.
    Example:
        CONVERSATION_FRONTEND_URL = "http://staging.chat.localhost:8080"
        url = "http://acme.staging.chat.localhost:8080/"
        -> returns "acme"
    """
    try:
        if not url:
            return None

        parsed = urlparse(url)
        hostname = parsed.hostname
        if not hostname:
            return None

        base_url = getattr(settings, 'CONVERSATION_FRONTEND_URL', None)
        if not base_url:
            return None

        base_host = urlparse(base_url).hostname
        if not base_host:
            return None

        parts = hostname.split('.')
        base_parts = base_host.split('.')

        if len(parts) > len(base_parts) and parts[-len(base_parts) :] == base_parts:
            return parts[-len(base_parts) - 1]

        return None
    except Exception:
        return None


def build_frontend_url(subdomain: str) -> str:
    """
    Builds frontend URL by inserting subdomain into CONVERSATION_FRONTEND_URL.
    Example:
        CONVERSATION_FRONTEND_URL = "http://staging.chat.localhost:8080"
        subdomain = "acme"
        -> "http://acme.staging.chat.localhost:8080"
    """
    base_url = getattr(settings, 'CONVERSATION_FRONTEND_URL', None)
    if not base_url:
        return None

    parsed = urlparse(base_url)
    base_host = parsed.hostname

    if not subdomain:
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))

    new_host = f"{subdomain}.{base_host}"
    new_netloc = new_host
    if parsed.port:
        new_netloc += f":{parsed.port}"

    return urlunparse((parsed.scheme, new_netloc, parsed.path, '', '', ''))


def validate_subdomain(subdomain, organization_id=None):
    """Validates subdomain and returns error message if invalid, None if valid"""
    if not subdomain:
        return None

    RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']

    if subdomain.lower() in RESERVED:
        return 'This subdomain is reserved.'

    query = Organization.objects.filter(subdomain=subdomain)
    if organization_id:
        query = query.exclude(id=organization_id)

    if query.exists():
        return 'Subdomain already taken.'

    return None


def validate_organization_name(name, organization_id=None):
    """Validates organization name and returns error message if invalid, None if valid"""
    if not name:
        return None

    name = ' '.join(name.split())
    RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']

    if len(name) <= 3:
        return 'Organization name must be longer than 3 characters.'

    if not re.match(r"^[a-zA-Z0-9 ']+$", name):
        return 'Only alphanumeric characters, spaces, and apostrophes allowed.'

    if name.lower() in RESERVED:
        return 'This name is reserved.'

    query = Organization.objects.filter(name__iexact=name)
    if organization_id:
        query = query.exclude(id=organization_id)

    if query.exists():
        return 'Organization name already taken.'

    return None
