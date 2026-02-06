import os

from dotenv import load_dotenv
load_dotenv(override=True)

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'progpt_backend.apps.db_models',
    'channels',
]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME'),
        'USER': os.environ.get('DB_USER'),
        'PASSWORD': os.environ.get('DB_PASSWORD'),
        'HOST': os.environ.get('DB_HOST'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}
print(f"DATABASES: {DATABASES}")
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dummy-key')
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'development')

IS_PROD = ENVIRONMENT != 'local'

CHANNEL_LAYERS_HOST_URL = os.getenv('CHANNEL_LAYERS_HOST_URL') if IS_PROD else 'redis://localhost:6379/0'
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [CHANNEL_LAYERS_HOST_URL],
            "symmetric_encryption_keys": [os.environ.get('CHANNEL_LAYER_KEY') if IS_PROD else 'secret_key'],
            # "connection_pool_kwargs": {
            #     "ssl_cert_reqs": None  # Todo: Check if this is needed
            # }
        },
    },
}

print(f"CHANNEL_LAYERS: {CHANNEL_LAYERS}, CHANNEL_LAYERS_HOST_URL: {CHANNEL_LAYERS_HOST_URL}")