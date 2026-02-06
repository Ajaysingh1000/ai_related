import subprocess
import sys
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Runs Celery workers for orchestrator and chunkworker queues concurrently.'

    def add_arguments(self, parser):
        parser.add_argument('--orchestrator-concurrency', type=int, default=5, help='Concurrency for orchestrator worker (1-10). Default is 5.')
        parser.add_argument('--chunkworker-concurrency', type=int, default=5, help='Concurrency for chunkworker worker (1-10). Default is 10.')
        parser.add_argument('--crawlworker-concurrency', type=int, default=5, help='Concurrency for crawlworker worker (1-10). Default is 10.')

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("Starting Celery Workers..."))

        # Get and validate concurrency values
        orchestrator_concurrency = options['orchestrator_concurrency']
        chunkworker_concurrency = options['chunkworker_concurrency']
        crawlworker_concurrency = options['crawlworker_concurrency']
        orchestrator_concurrency = orchestrator_concurrency if 1 <= orchestrator_concurrency <= 10 else 5
        chunkworker_concurrency = chunkworker_concurrency if 1 <= chunkworker_concurrency <= 10 else 10
        crawlworker_concurrency = crawlworker_concurrency if 1 <= crawlworker_concurrency <= 10 else 10

        orchestrator_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "orchestrator_queue",
            f"--concurrency={orchestrator_concurrency}",
            "-n",
            "orchestrator@%h",
            "--loglevel=INFO",
            "--pool=threads"
        ]

        chunkworker_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "chunk_queue",
            f"--concurrency={chunkworker_concurrency}",
            "-n",
            "chunkworker@%h",
            "--loglevel=INFO",
            "--pool=threads"
        ]

        crawlworker_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "crawler_queue",
            f"--concurrency={crawlworker_concurrency}",
            "-n",
            "crawlworker@%h",
            "--loglevel=INFO",
            "--pool=threads",
            "--prefetch-multiplier=1",
            "--without-gossip",
            "--without-mingle",
        ]

        embeddingsworker_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "embeddings_queue",
            "--concurrency=1",
            "-n",
            "embeddingsworker@%h",
            "--loglevel=INFO",
            "--pool=solo",
            "--prefetch-multiplier=1"
        ]

        # Start both as separate processes
        process_orchestrator = subprocess.Popen(orchestrator_cmd, stdout=sys.stdout, stderr=sys.stderr)
        process_chunkworker = subprocess.Popen(chunkworker_cmd, stdout=sys.stdout, stderr=sys.stderr)
        process_crawlworker = subprocess.Popen(crawlworker_cmd, stdout=sys.stdout, stderr=sys.stderr)
        process_embeddingsworker = subprocess.Popen(embeddingsworker_cmd, stdout=sys.stdout, stderr=sys.stderr)

        # Wait for either to exit first (blocking call).
        # If you want the command to exit only when both are done,
        # you can do p_runserver.wait() followed by p_celery.wait().
        try:
            process_orchestrator.wait()
        except KeyboardInterrupt:
            pass

        try:
            process_chunkworker.wait()
        except KeyboardInterrupt:
            pass

        try:
            process_crawlworker.wait()
        except KeyboardInterrupt:
            pass

        try:
            process_embeddingsworker.wait()
        except KeyboardInterrupt:
            pass

        self.stdout.write(self.style.WARNING("Processes have been terminated."))
