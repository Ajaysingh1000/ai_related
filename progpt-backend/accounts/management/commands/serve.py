import subprocess
import sys
from django.core.management.base import BaseCommand
from django.conf import settings


class Command(BaseCommand):
    help = 'Runs Celery workers together.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("Starting Celery Workers..."))

        # Define the commands you want to run
        orchestrator_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "orchestrator_queue",
            "--concurrency=5",
            "-n",
            "orchestrator@%h",
            "--loglevel=INFO",
        ]
        chunkworker_cmd = [
            "celery",
            "-A",
            "progpt_backend",
            "worker",
            "-Q",
            "chunk_queue",
            "--concurrency=10",
            "-n",
            "chunkworker@%h",
            "--loglevel=INFO",
        ]

        # Start both as separate processes
        process_orchestrator = subprocess.Popen(
            orchestrator_cmd, stdout=sys.stdout, stderr=sys.stderr
        )
        process_chunkworker = subprocess.Popen(
            chunkworker_cmd, stdout=sys.stdout, stderr=sys.stderr
        )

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

        self.stdout.write(self.style.WARNING("Processes have been terminated."))
