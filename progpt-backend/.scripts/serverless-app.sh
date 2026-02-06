#!/bin/sh

VENV_DIR="venv"
# ANSI escape sequence for green text
GREEN='\033[0;32m'
# Reset color sequence
NC='\033[0m'

if [ -z "$(ls -A "$VENV_DIR")" ]; then
    echo -e "Directory '$VENV_DIR' is empty. Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
    echo -e "Virtual environment created inside '$VENV_DIR'."
else
    echo -e "Directory '$VENV_DIR' is not empty. Virtual environment creation skipped."
fi

echo -e "Activating the virtual environment..."
# Adjust the following line if you're using a different shell than bash
. "$VENV_DIR/bin/activate"


# Install the project dependencies
pip3 install --no-cache-dir -r requirements.txt --use-deprecated=legacy-resolver

PGPASSWORD="$DATABASE_PASSWORD" psql -h "$DATABASE_HOST" -p "$DATABASE_PORT" -U "$DATABASE_USER" -d "$DATABASE_NAME_SIGNUP" -c "CREATE EXTENSION IF NOT EXISTS vector;"


# python manage.py migrate --fake projects zero

# python manage.py showmigrations

# Command to make migrations
python3 manage.py makemigrations --merge

# Command to migrate the migrations
python3 manage.py migrate

# Collects static files
python3 manage.py collectstatic --noinput

# # Initiate cron jobs
# python manage.py crontab add

# There is these extra files that loads the plan_data, model_details, embedding_model_details into the database
python3 manage.py loadalldata

export DJANGO_SUPERUSER_USERNAME="admin"
export DJANGO_SUPERUSER_EMAIL="admin@example.com"
export DJANGO_SUPERUSER_PASSWORD="Discodancer@progpt"

python manage.py createsuperuser --no-input || true

echo "Superuser created (or already exists)."

python manage.py runapscheduler &
# # Gunicorn runs the application on prod mode for the nginx to fetch it
# python manage.py runserver
# gunicorn progpt_backend.asgi:application -b 0.0.0.0:8000 --worker-tmp-dir /dev/shm -w 4 -k uvicorn_worker.UvicornWorker --timeout 7200
uvicorn progpt_backend.asgi:application --host 0.0.0.0 --port 80 --workers 4 --timeout-keep-alive 7200
# daphne -b 0.0.0.0 -p 80 progpt_backend.asgi:application
# exec supervisord -c /etc/supervisor/conf.d/supervisord.conf