import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'progpt_backend.settings')
django.setup()  # Add this line to initialize Django before imports

from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator

# Import after django.setup()
import chatbot.routing

# import projects.routing
from .middleware.websocket_jwt_middleware import JWTAuthMiddleware

django_asgi_app = get_asgi_application()

# Combine websocket URL patterns from chatbot and projects apps
websocket_urlpatterns = chatbot.routing.websocket_urlpatterns  # + projects.routing.websocket_urlpatterns

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        # "websocket": URLRouter(websocket_urlpatterns)
        "websocket": AllowedHostsOriginValidator(JWTAuthMiddleware(URLRouter(websocket_urlpatterns))),
    }
)
