import os
from django.core.management.base import BaseCommand, CommandError
from django.core.management import call_command


class Command(BaseCommand):
    help = "Deletes all migration files in all apps (except __init__.py), then runs makemigrations and migrate."

    def handle(self, *args, **kwargs):
        # Step 1: Delete migration files
        from django.apps import apps

        apps_dirs = [app.path for app in apps.get_app_configs()]

        for app_dir in apps_dirs:
            migrations_dir = os.path.join(app_dir, 'migrations')

            if os.path.exists(migrations_dir):
                self.stdout.write(f"Processing: {migrations_dir}")

                for file_name in os.listdir(migrations_dir):
                    file_path = os.path.join(migrations_dir, file_name)

                    # Skip directories and __init__.py
                    if file_name == '__init__.py' or os.path.isdir(file_path):
                        continue

                    try:
                        os.remove(file_path)
                        self.stdout.write(f"Deleted: {file_name}")
                    except Exception as e:
                        self.stderr.write(f"Error deleting {file_name}: {e}")
            else:
                self.stdout.write(f"Skipping: {app_dir} (No migrations folder)")

        self.stdout.write(self.style.SUCCESS("All migration files cleared, except __init__.py."))

        # Step 2: Run makemigrations
        self.stdout.write("Running makemigrations...")
        try:
            call_command("makemigrations")
            self.stdout.write(self.style.SUCCESS("Makemigrations completed successfully."))
        except CommandError as e:
            self.stderr.write(f"Error during makemigrations: {e}")

        # Step 3: Run migrate
        self.stdout.write("Running migrate...")
        try:
            call_command("migrate")
            self.stdout.write(self.style.SUCCESS("Migrations applied successfully."))
        except CommandError as e:
            self.stderr.write(f"Error during migrate: {e}")
