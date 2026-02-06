from datetime import datetime, timedelta
from django.contrib.auth.models import User
from accounts.cron_job.mailchimp_api import SendEmailMailChimp


def get_email():
    seven_days_ago = datetime.now() - timedelta(days=7)

    user_obj = User.objects.filter(date_joined__gte=seven_days_ago)
    for i in user_obj:
        data = {"email_address": i.email, "status": "subscribed", "merge_fields": {"FNAME": i.first_name, "LNAME": i.last_name}, "tags": ["ProGPT_Signups"]}
        obj = SendEmailMailChimp(data)
        obj.send_request()
    return
