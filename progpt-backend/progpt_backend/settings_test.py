# ==============================================================================
#
#               COMPLETE DJANGO SETTINGS FOR PYTEST (v6 - Final)
#
# This file is a self-contained configuration for running tests.
# It does NOT import from the main settings.py file. This is crucial for
# creating a reliable, secure, and fast testing environment.
#
# ==============================================================================

import os
from pathlib import Path
from datetime import timedelta
from cryptography.fernet import Fernet  # Import for key generation
from dotenv import load_dotenv

load_dotenv(override=True)
# --- Core Paths and Secrets ---
BASE_DIR = Path(__file__).resolve().parent.parent
# REVERTED: This key is for Django's core functions (signing), not Fernet.

SECRET_KEY = 'a-dummy-secret-key-for-testing-only-12345!@#$%^'
DEBUG = False
ALLOWED_HOSTS = ['localhost', 'testserver']
APPEND_SLASH = False
ROOT_URLCONF = 'progpt_backend.urls'
TIME_ZONE = 'Asia/Kolkata'
LANGUAGE_CODE = 'en-us'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')

AZURE_API_KEY = os.getenv('AZURE_API_KEY')
AZURE_ENDPOINT = os.getenv('AZURE_ENDPOINT')
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')

# --- Installed Applications ---
INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'channels',
    'rest_framework',
    'django_apscheduler',
    'accounts',
    'projects',
    'chatbot',
    'analytics',
    'corsheaders',
    'rest_framework_simplejwt',
    'rest_framework.authtoken',
    'notifications',
    'super_admin',
]


# --- Middleware ---
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# --- Database Configuration ---
# ADDED: Top-level variables for code that imports them directly.
DATABASE_NAME_SIGNUP = os.getenv('DATABASE_NAME_SIGNUP', 'postgres')
DATABASE_USER = os.getenv('DATABASE_USER', 'postgres')
DATABASE_PASSWORD = os.getenv('DATABASE_PASSWORD', 'postgres')
DATABASE_HOST = os.getenv('DATABASE_HOST', 'localhost')
DATABASE_PORT = os.getenv('DATABASE_PORT', '5432')
DATABASE_NAME_EMBEDDINGS = os.getenv('DATABASE_NAME_EMBEDDINGS', 'test_embeddings_db')
DATABASE_NAME_HISTORY = os.getenv('DATABASE_NAME_HISTORY', 'test_history_db')

# This dictionary is used by Django's core machinery.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': DATABASE_NAME_SIGNUP,
        'USER': DATABASE_USER,
        'PASSWORD': DATABASE_PASSWORD,
        'HOST': DATABASE_HOST,
        'PORT': DATABASE_PORT,
    }
}
# Tells Django's test runner to create a separate database named 'test_postgres'.
# DATABASES["default"]["TEST"] = {
#     "NAME": "test_postgres",
# }


# --- Templates and Static/Media Files ---
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'test-staticfiles')
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]
MEDIA_ROOT = os.path.join(BASE_DIR, 'test-media')
MEDIA_URL = '/media/'
STORAGES = {
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
FIXTURE_DIRS = [os.path.abspath(os.path.join(BASE_DIR, 'progpt_backend/fixtures'))]


# --- Test-Specific Service Configurations (FAST & IN-MEMORY) ---
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
ASGI_APPLICATION = 'progpt_backend.asgi.application'
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'
SUBDOMAIN_FRONTEND_URL = os.getenv('SUBDOMAIN_FRONTEND_URL', '')


# --- Dummy Values for ALL Environment Variables from settings.py ---
IS_PROD = False
SENTRY_DSN = None
ENVIRONMENT = 'test'
BASE_URL = "http://testserver"
FRONTEND_URL = "http://localhost:3000"

FREE_PLAN = 'plan_free_test'
STANDARD_PLAN = 'plan_standard_test'
PREMIUM_PLAN = 'plan_premium_test'

OPENAI_API_KEY = "sk-dummy-test-key"
ENCRYPTION_KEY = Fernet.generate_key().decode('utf-8')
ANTHROPIC_API_KEY = "dummy-anthropic-key"
AZURE_API_KEY = "dummy-azure-key"
AZURE_ENDPOINT = "https://dummy.azure.com"
AWS_ACCESS_KEY_ID = "dummy_aws_access_key"
AWS_SECRET_ACCESS_KEY = "dummy_aws_secret_key"
AWS_STORAGE_BUCKET_NAME = "test-bucket"
AWS_S3_REGION_NAME = "us-east-1"
AWS_SQS_QUEUE_URL = "https://dummy.sqs.url/test-queue"

MS_TEAMS_APP_ID = "dummy-ms-teams-id"
MS_TEAMS_TENANT_ID = "dummy-ms-teams-tenant"
MS_TEAMS_APP_PASSWORD = "dummy-ms-teams-password"
SLACK_CLIENT_ID = "dummy-slack-id"
SLACK_CLIENT_SECRET = "dummy-slack-secret"
SLACK_REDIRECT_URI = "https://test.com/slack/callback"
SLACK_SIGNING_SECRET = "dummy-slack-signing-secret"
MS_GRAPH_TENANT_ID = "dummy-ms-graph-tenant"
MS_GRAPH_CLIENT_ID = "dummy-ms-graph-id"
MS_GRAPH_REDIRECT_URI = "https://test.com/msgraph/callback"
MS_GRAPH_CLIENT_SECRET = "dummy-ms-graph-secret"

CHROMA_ROOT = os.path.join(BASE_DIR, 'test-chroma-databases')
TESSERACT_CMD = ''
LLM_SHERPA_URL = ''
FILE_CRAWLER_CHUNK_SIZE = 5
MAX_WORKERS = 1


# --- Auth and API Framework Settings ---
AUTHENTICATION_BACKENDS = [
    'accounts.custom_auth_backends.EmailBackend',
    'django.contrib.auth.backends.ModelBackend',
]
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ('rest_framework_simplejwt.authentication.JWTAuthentication',),
    'TEST_REQUEST_DEFAULT_FORMAT': 'json',
}
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'USER_AUTHENTICATION_RULE': 'progpt_backend.customclasses.default_user_authentication_rule',
}


# --- CORS (Cross-Origin Resource Sharing) ---
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [BASE_URL, FRONTEND_URL]

CONVERSATION_FRONTEND_URL = os.getenv('CONVERSATION_FRONTEND_URL')
SSO_REDIRECT_URI = os.getenv('SSO_REDIRECT_URI')


TOKEN_EXPIRATION_DURATION = 24

# --- Logging ---
LOGGING = {
    'version': 1,
    'disable_existing_loggers': True,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
}
