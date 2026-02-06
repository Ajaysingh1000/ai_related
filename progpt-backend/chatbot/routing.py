from django.urls import re_path
from .consumers import ExternalConversationListConsumer, LiveChatMessageConsumer, HealthCheckConsumer, CrawlStatusConsumer, EndPlatformResponseConsumer
from chatbot.consumers.websocket_stream import GraphStreamConsumer
from chatbot.consumers.embedbot_stream import EmbedBotStream

websocket_urlpatterns = [
    re_path(r'external-conversations-list/(?P<project_id>[-\w]+)/$', ExternalConversationListConsumer.as_asgi()),
    re_path(r'conversations-messages/(?P<conversation_id>[-\w]+)/$', LiveChatMessageConsumer.as_asgi()),
    re_path(r'crawl-status/(?P<project_id>[-\w]+)/$', CrawlStatusConsumer.as_asgi()),
    re_path(r'health-check/$', HealthCheckConsumer.as_asgi()),
    re_path(r'graph-stream/(?P<project_id>[-\w]+)/$', GraphStreamConsumer.as_asgi()),
    re_path(r'eu/chat-response/(?P<organization_id>[-\w]+)/$', EndPlatformResponseConsumer.as_asgi()),
    re_path(r'embed-stream/(?P<project_id>[-\w]+)/$', EmbedBotStream.as_asgi()),
]
