from __future__ import absolute_import, unicode_literals
import os
from celery import Celery
from celery import shared_task
from kombu import Exchange, Queue
from enum import Enum


# Set the default Django settings module
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "progpt_backend.settings")

app = Celery('progpt_backend')

# Load task modules from all registered Django app configs
app.config_from_object("django.conf:settings", namespace="CELERY")


class QueueType(Enum):
    ORCHESTRATOR = 'orchestrator_queue'
    CHUNK = 'chunk_queue'
    CRAWLER = 'crawler_queue'
    EMBEDDINGS = 'embeddings_queue'


# Define queues
app.conf.task_queues = (
    Queue(QueueType.ORCHESTRATOR, Exchange('orchestrator_exchange'), routing_key='orchestrator_queue'),
    Queue(QueueType.CHUNK, Exchange('chunk_exchange'), routing_key='chunk_queue'),
    Queue(QueueType.CRAWLER, Exchange('crawler_exchange'), routing_key='crawler_queue'),
    Queue(QueueType.EMBEDDINGS, Exchange('embeddings_exchange'), routing_key='embeddings_queue'),
)

# Set default queue so that any unspecified tasks go here (optional)
app.conf.task_default_queue = 'orchestrator_queue'
app.conf.task_default_exchange = 'orchestrator_exchange'
app.conf.task_default_routing_key = 'orchestrator_queue'

app.conf.task_reject_on_worker_lost = True

app.autodiscover_tasks()
