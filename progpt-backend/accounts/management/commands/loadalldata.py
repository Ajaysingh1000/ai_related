import os
import glob
from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.management import call_command


class Command(BaseCommand):
    help = "Load all fixture files from directories specified in FIXTURE_DIRS"

    def handle(self, *args, **options):
        loaded = False
        for fixture_dir in settings.FIXTURE_DIRS:
            # Use glob to find JSON files (adjust pattern if you use other formats)
            pattern = os.path.join(fixture_dir, '*.json')
            for fixture_file in glob.glob(pattern):
                self.stdout.write(f"Loading fixture: {fixture_file}")
                call_command('loaddata', fixture_file)
                loaded = True

        if not loaded:
            self.stdout.write("No fixture files found in FIXTURE_DIRS.")
