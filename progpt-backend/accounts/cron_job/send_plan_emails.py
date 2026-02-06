from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from progpt_backend.emails import SendUserEmailForPlans
from accounts.models import Profile, PlansAndFeature


def send_emails_job():
    try:
        today = timezone.localtime()
        two_days_after_current_day = today + timedelta(days=2)
        one_day_before_current_day = today - timedelta(days=1)
        profile_of_users_to_notify_before_expiry = Profile.objects.filter(
            plan_expiry_at__lte=two_days_after_current_day, plan_expiry_at__gte=today
        )

        for user_profile in profile_of_users_to_notify_before_expiry:
            expiry_date = user_profile.plan_expiry_at
            subscription_name = user_profile.subscription.plan_name.name
            user = user_profile.user

            if (
                today < expiry_date
                and expiry_date <= two_days_after_current_day
                and subscription_name != 'free'
                and not user_profile.is_canceled_monthly_pay
            ):
                SendUserEmailForPlans(
                    template_name='Reminder_emails.html',
                    mail_subject='Your plan is going to renew soon!',
                    to_email=user.email,
                    email_type='ExpiryWarning',
                    username=user.username,
                    description={
                        'heading': 'Your plan is going to renew soon!',
                        'plan_name': f'Just a quick reminder that your plan will renew in 2 days, on {expiry_date.date()}.',
                        'para': 'To keep enjoying our services without interruption, please maintain a sufficient balance in your account or consider updating to one of our plans. We offer more features, better flexibility, and priority support.',
                    },
                )
                print(f'{today} -> Mail Has been sent to: {user.email}')

            elif expiry_date >= one_day_before_current_day and subscription_name == 'free':
                SendUserEmailForPlans(
                    template_name='Reminder_emails.html',
                    mail_subject='Your free plan has been expired! Upgrade now.',
                    to_email=user.email,
                    email_type='ExpiryNotice',
                    username=user.username,
                    description={
                        'heading': 'Your free plan has been expired! Upgrade now.',
                        'plan_name': f'Just a quick reminder that your free plan has been expired on {expiry_date.date()}.',
                        'para': 'To keep enjoying our services, Please update to our plans (Standard, Premium, Custom). We offer more features, better flexibility, and priority support.',
                    },
                )
                print(f'{today} -> Mail has been sent to: {user.email}')
            elif (
                today < expiry_date
                and expiry_date <= two_days_after_current_day
                and subscription_name == 'free'
            ):
                SendUserEmailForPlans(
                    template_name='Reminder_emails.html',
                    mail_subject='Your free plan is going to expire soon! Upgrade now.',
                    to_email=user.email,
                    email_type='ExpiryNotice',
                    username=user.username,
                    description={
                        'heading': 'Your free plan is going to expire soon! Upgrade now.',
                        'plan_name': f'Just a quick reminder that your free plan will expire in 2 days, on {expiry_date.date()}.',
                        'para': 'To keep enjoying our services without interruption, please consider updating to one of our plans. We offer more features, better flexibility, and priority support.',
                    },
                )
                print(f'{today} -> Mail Has been sent to : {user.email}')
            else:
                print(f'{today} -> No mail has been sent to : {user.email}')
    except Exception as e:
        print(f'error: {str(e)}')
