'''
WSGI config for progpt_backend project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/4.2/howto/deployment/wsgi/
'''

import os
from django.conf import settings
from django.core.wsgi import get_wsgi_application
from whitenoise import WhiteNoise


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'progpt_backend.settings')

application = get_wsgi_application()

if settings.DEBUG is False:
    application = WhiteNoise(application, root="/progpt-backend/static")
