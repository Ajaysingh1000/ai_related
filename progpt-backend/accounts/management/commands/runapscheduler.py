import time
import subprocess
import logging

from django.conf import settings

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from django.core.management.base import BaseCommand
from django_apscheduler.jobstores import DjangoJobStore
from django_apscheduler.models import DjangoJobExecution
from django_apscheduler import util

from accounts.cron_job.send_plan_emails import send_emails_job
from accounts.cron_job.auto_recrawl import auto_recrawl_cron_job, auto_crawl_for_s3
from accounts.cron_job import get_all_users
from notifications.send_lead_notification_cron import send_lead_notifications_cron
from accounts.cron_job.external_conversation_session_out import external_conversation_timeout
from projects.utils.utils import delete_temp_data_from_google_drive_and_onedrive


logger = logging.getLogger(__name__)

CRON_DAY_OF_WEEK = settings.CRON_DAY_OF_WEEK
CRON_HOUR = settings.CRON_HOUR
CRON_MINUTE = settings.CRON_MINUTE

# Configure logging
logging.basicConfig(
    filename='.logs/manage_workers.log',
    level=logging.INFO,
    format='%(asctime)s %(levelname)s:%(message)s',
)


def cron_job():
    try:
        # print('cron job...')
        send_emails_job()
    except Exception as e:
        logger.info(f'error: In send_plan_emails => {str(e)}')
        print(f'error: In send_plan_emails => {str(e)}')


def get_email_list():
    try:
        get_all_users.get_email()
    except Exception as e:
        logger.info(f'error: In get_email => {str(e)}')
        print(f'error: In get_email => {str(e)}')


# The `close_old_connections` decorator ensures that database connections, that have become
# unusable or are obsolete, are closed before and after your job has run. You should use it
# to wrap any jobs that you schedule that access the Django database in any way.
@util.close_old_connections
def delete_old_job_executions(max_age=604_800):
    """
    This job deletes APScheduler job execution entries older than `max_age` from the database.
    It helps to prevent the database from filling up with old historical records that are no
    longer useful.

    :param max_age: The maximum length of time to retain historical job execution records.
                Defaults to 7 days.
    """
    DjangoJobExecution.objects.delete_old_job_executions(max_age)


class Command(BaseCommand):
    help = 'Runs APScheduler.'

    def handle(self, *args, **options):
        scheduler = BackgroundScheduler(timezone=settings.TIME_ZONE)
        scheduler.add_jobstore(DjangoJobStore(), 'default')
        scheduler.add_job(
            # cron_job,
            get_email_list,
            trigger=CronTrigger(day_of_week=CRON_DAY_OF_WEEK, hour=CRON_HOUR, minute=CRON_MINUTE),
            # trigger=CronTrigger(minute="*"),  # run every minute
            id='cron_job',
            max_instances=1,
            replace_existing=True,
        )
        logger.info('Added job "get_email_job".')
        scheduler.add_job(
            auto_recrawl_cron_job,
            trigger=CronTrigger(hour=CRON_HOUR, minute=CRON_MINUTE),
            id='auto_re-crawl_jobs',
            max_instances=1,
            replace_existing=True,
        )
        logger.info('Added job "auto_recrawl_cron_job".')

        scheduler.add_job(
            external_conversation_timeout,
            trigger=CronTrigger(hour='*'),
            id='external_conversation_timeout',
            max_instances=1,
            replace_existing=True,
        )
        logger.info('Added job "external_conversation_timeout".')
        scheduler.add_job(
            delete_old_job_executions,
            trigger=CronTrigger(day_of_week='mon', hour='00', minute='00'),
            id='delete_old_job_executions',
            max_instances=1,
            replace_existing=True,
        )

        logger.info('Added weekly job: "delete_old_job_executions".')

        # Add the lead notifications job - runs at 8 AM daily
        scheduler.add_job(
            send_lead_notifications_cron,
            trigger=CronTrigger(hour='8', minute='0'),  # Runs at 8:00 AM
            id='lead_notifications_job',
            max_instances=1,
            replace_existing=True,
        )
        logger.info('Added job "lead_notifications_job".')

        scheduler.add_job(
            delete_temp_data_from_google_drive_and_onedrive,
            trigger=CronTrigger(hour='8', minute='0'),  # Runs at 8:00 AM
            id='delete_temp_data_from_google_drive_and_onedrive',
            max_instances=1,
            replace_existing=True,
        )

        scheduler.add_job(
            auto_crawl_for_s3,
            trigger=CronTrigger(hour=CRON_HOUR, minute=CRON_MINUTE),
            id="update_s3_data_sources",
            max_instances=1,
            replace_existing=True,
        )
        logger.info('Added job "update_s3_data_sources".')

        try:
            logger.info('Starting scheduler...')
            scheduler.start()
            # Keep the script unning
            while True:
                time.sleep(1)
        except (KeyboardInterrupt, SystemExit):
            logger.info('Stopping scheduler...')
            scheduler.shutdown()
            logger.info('Scheduler shut down successfully!')
