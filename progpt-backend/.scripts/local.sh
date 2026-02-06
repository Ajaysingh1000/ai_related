pip3 install --no-cache-dir -r requirements.txt

python manage.py rqworker default --settings $DJANGO_SETTINGS_MODULE
