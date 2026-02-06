import os
import csv
from datetime import datetime, timedelta
from threading import Thread

from django.conf import settings
from django.utils import timezone

from .models import LeadNotification
from chatbot.models import ProjectLead
from progpt_backend.emails import send_lead_email


def get_time_period_from_hours(hours):
    """
    Convert hours to time period string
    """
    time_periods = {
        "1_days": "Last 24 hours",
        "2_days": "Last 2 days ",
        "7_days": "Last week ",
        "14_days": "Last 2 weeks",
        "30_days": "Last month",
        "90_days": "Last quarter",
        "180_days": "Last 6 months",
    }  # 1 day = 24 hours  # 2 days = 48 hours  # 7 days = 168 hours  # 2 weeks = 336 hours  # 30 days = 720 hours  # 90 days = 2160 hours  # 365 days = 8760 hours
    return time_periods.get(hours, "1_days")


def get_hours_from_time_period(time_period):
    """
    Convert time period string to hours
    """
    time_periods = {"1_days": 24, "2_days": 48, "7_days": 168, "14_days": 336, "30_days": 720, "90_days": 2160, "180_days": 4320}  # 1 day = 24 hours  # 2 days = 48 hours  # 7 days = 168 hours  # 2 weeks = 336 hours  # 30 days = 720 hours  # 90 days = 2160 hours  # 365 days = 8760 hours
    return time_periods.get(time_period, 24)


def generate_lead_csv(leads_list, project_name, hours):
    """Generate CSV file for leads and return file path"""
    try:
        # Create leads directory if it doesn't exist
        leads_dir = os.path.join(settings.MEDIA_ROOT, 'leads_reports')
        os.makedirs(leads_dir, exist_ok=True)

        # Generate unique filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'Leads_{project_name}_{get_time_period_from_hours(hours)}.csv'
        filepath = os.path.join(leads_dir, filename)

        # Write leads to CSV
        with open(filepath, 'w', newline='') as csvfile:
            fieldnames = ['Name', 'Email', 'Phone Number', 'Score', 'Type']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for lead in leads_list:
                writer.writerow({'Name': lead['name'], 'Email': lead['email'], 'Phone Number': lead['phone_number'], 'Score': lead['score'], 'Type': lead['type']})

        return filepath

    except Exception as e:
        return None


def process_notification_in_background(notifications_query, current_time):
    project_notifications = {}
    for notification in notifications_query:
        project_id = notification.project_id
        if project_id not in project_notifications:
            project_notifications[project_id] = {'notifications': [], 'earliest_created_at': notification.last_sent_at or notification.created_at}
        project_notifications[project_id]['notifications'].append(notification)

        notification_time = notification.last_sent_at or notification.created_at
        if notification_time < project_notifications[project_id]['earliest_created_at']:
            project_notifications[project_id]['earliest_created_at'] = notification_time

    emails_sent = []
    all_leads_to_update = []

    for notification in notifications_query:
        hours = get_hours_from_time_period(notification.time_period)
        project_id = notification.project_id
        notification_threshold = project_notifications[project_id]['earliest_created_at'] + timedelta(hours=hours)

        if current_time >= notification_threshold:
            cutoff_time = current_time - timedelta(hours=hours)
            capitalized_types = [lt.capitalize() for lt in notification.lead_types.values_list('name', flat=True)]

            matching_leads = ProjectLead.objects.filter(project=notification.project, lead__type__in=capitalized_types, lead__is_sent=False).select_related('lead')
            all_leads_to_update.extend(matching_leads)

            leads_list = []
            for project_lead in matching_leads:
                lead = project_lead.lead
                lead_details = {"name": lead.name, "email": lead.email, "phone_number": lead.phone_number, "score": lead.score, "type": lead.type}
                leads_list.append(lead_details)

            if leads_list:
                csv_file_path = generate_lead_csv(leads_list, notification.project.name, notification.time_period)

                subject = f"Leads acquired by ProGPT Agent - {notification.project.name}"
                if send_lead_email(notification.email, subject, leads_list, csv_file_path, notification.project.name, get_time_period_from_hours(notification.time_period)):

                    notification.last_sent_at = current_time
                    notification.save()
                    emails_sent.append({'notification_email': notification.email, 'lead_email': lead.email, 'created_at': lead.created_at})

                if os.path.exists(csv_file_path):
                    os.remove(csv_file_path)

    if all_leads_to_update:
        for project_lead in all_leads_to_update:
            if project_lead and project_lead.lead:
                project_lead.lead.is_sent = True
                project_lead.lead.save()
    print(f"Successfully sent {len(emails_sent)} notifications")


def send_lead_notifications_cron():
    """
    Cron function to send notifications for leads based on created_at + time_period.
    Runs the process in a background thread.
    """
    try:
        current_time = timezone.now()
        notifications_query = LeadNotification.objects.filter(is_enabled=True)
        print(f"Found {len(notifications_query)} notifications")

        t = Thread(target=process_notification_in_background, args=(notifications_query, current_time))
        t.start()
        t.join()
        return True, "Notification processing started in background thread."
    except Exception as e:
        print(f"Error in send_lead_notifications_cron: {e}")
        return False, str(e)
