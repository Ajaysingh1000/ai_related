#!/bin/sh

# set -o allexport
# . .env
# set +o allexport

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
pip3 install --no-cache-dir -r requirements.txt

# Command to make migrations
# python3 manage.py makemigrations

# # Command to migrate the migrations
# python3 manage.py migrate 

# # Collects static files
# python3 manage.py collectstatic --noinput

# # # Initiate cron jobs
# # python manage.py crontab add



python manage.py runcelery
# # Gunicorn runs the application on prod mode for the nginx to fetch it
# gunicorn progpt_backend.wsgi:application --bind 0.0.0.0:8000 --worker-tmp-dir /dev/shm --workers 4 --worker-class uvicorn.workers.UvicornH11Worker --timeout 7200 -k gevent
# exec supervisord -c /etc/supervisor/conf.d/supervisord.conf