import os
import traceback

import dns.resolver
import urllib.parse
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.template.loader import render_to_string

from accounts.const import (
    EMAIL_DESCRIPTION_FORGET_PASSWORD,
    EMAIL_DESCRIPTION_REGISTER_USER,
    EMAIL_DESCRIPTION_RESEND_VERIFICATION_MAIL,
)
from accounts.models import MicrosoftAppConfigSSO


class DomainException(Exception):
    pass


def check_email_validity(email):
    try:
        validate_email(email)
        domain = email.split('@')[1]
        dns.resolver.resolve(domain, 'MX')
    except ValidationError:
        raise ValidationError(f"Invalid email format: {email}")
    except Exception as e:
        raise DomainException(f"Invalid email domain: {domain}")


def SendUserEmail(
    to_email,
    email_type,
    token=None,
    username=None,
    Invitation_token=None,
    Extra_info=None,
    # template_name=None,
    # mail_subject=None,
):
    try:
        check_email_validity(to_email)
        frontend_url = settings.FRONTEND_URL
        subdomain_frontend_url = settings.SUBDOMAIN_FRONTEND_URL
        message, mail_subject = '', ''
        if email_type.startswith('auth:'):
            email_type = email_type.split(':')[1]
            description, url_link, mail_subject = '', '', ''

            if email_type == 'Forgot':
                mail_subject = 'Password Reset Request for Your ProGPT Account'
                # Use subdomain-specific URL if provided in Extra_info
                reset_frontend_url = Extra_info.get('frontend_url') if Extra_info else None
                if reset_frontend_url:
                    url_link = f'{reset_frontend_url}/reset-password/{token}'
                else:
                    url_link = f'{frontend_url}/reset-password/{token}'
                description = EMAIL_DESCRIPTION_FORGET_PASSWORD
            elif email_type == 'account-activate':
                mail_subject = 'Confirm Your ProGPT Account Registration'
                url_link = f'{frontend_url}/activate/{token}'
                description = EMAIL_DESCRIPTION_REGISTER_USER
            elif email_type == 'Verify':
                mail_subject = 'Verify Your Email Address for Your ProGPT Account'
                url_link = f'{frontend_url}/activate/{token}'
                description = EMAIL_DESCRIPTION_RESEND_VERIFICATION_MAIL
            message = render_to_string(
                'email_template.html',
                {
                    'url_link': url_link,
                    'description': description,
                    'email_type': email_type,
                    'username': username,
                },
            )
        elif email_type.startswith('organization_invitation:'):
            email_type = email_type.split(':')[1]
            organization_id = Extra_info.get('organization_id', '<organization_id>')
            organization_name = Extra_info.get('organization_name', '<organization_name>')
            organization_role = Extra_info.get('organization_role', '<organization_role>')
            invited_by = Extra_info.get('invited_by', '[invited_by]')
            org_subdomain = Extra_info.get('org_subdoamin', '')

            description, url_link, mail_subject = '', '', ''
            if email_type == 'Active_user':
                mail_subject = f"You're Invited to Join {organization_name}"
                url_link = f'{frontend_url}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
                description = 'You have been invited to join the organization.'

            elif email_type == 'unregister_user':
                mail_subject = f"You're Invited to Join {organization_name}"
                url_link = f'{frontend_url}/register?invitation-token={Invitation_token}&email={to_email}&org={urllib.parse.quote(organization_name)}&name={Extra_info.get("name", "")}'
                description = 'You have been invited to join the organization.'

            if "organization" not in organization_name.lower():
                organization_name = organization_name + "'s Organization"

            # Handle different email types with appropriate templates
            if email_type == 'Existing_user' and organization_role == 'end_user':
                # Use end_user_invitation template for existing end users
                frontend_url_for_end_user = Extra_info.get('frontend_url', f'https://{org_subdomain}.{subdomain_frontend_url}')
                url_link = f'{frontend_url_for_end_user}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
                mail_subject = f"You're Invited to Join {organization_name}"
                message = render_to_string(
                    'end_user_invitation.html',
                    {
                        'url_link': url_link,
                        'username': username,
                        'organization_name': organization_name,
                        'invited_by': invited_by,
                        'project_name': None,  # No project for organization invitation
                        'password': None,  # No password for existing users
                        'email_type': email_type,
                    },
                )
            else:
                message = render_to_string(
                    str('organization_invitation.html'),
                    {
                        'url_link': url_link,
                        'username': username,
                        'organization_name': organization_name,
                        'organization_role': (organization_role if organization_role != 'user' else 'member'),
                        'invited_by': invited_by,
                    },
                )
        elif email_type.startswith('project_invitation:'):
            email_type = email_type.split(':')[1]
            organization_id = Extra_info.get('organization_id', '<organization_id>')
            organization_name = Extra_info.get('organization_name', '<organization_name>')
            organization_role = Extra_info.get('organization_role', '<organization_role>')
            project_name = Extra_info.get('project_name', '<project_name>')
            project_role = Extra_info.get('project_role', '<project_role>')
            invited_by = Extra_info.get('invited_by', '<invited_by>')
            org_subdomain = Extra_info.get('org_subdoamin', '')

            description, url_link, mail_subject = '', '', ''

            if email_type == 'organization_member':
                mail_subject = f"You're Invited to Join a Project in {organization_name}"
                url_link = f'{frontend_url}/register?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'

                description = 'You have been assigned to a project within the organization.'

            elif email_type == 'Active_user':
                mail_subject = f"You're Invited to Join a Project in {organization_name}"
                url_link = f'{frontend_url}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
                description = 'You have been assigned to a project within the organization.'

            elif email_type == 'Unregistered_user':
                mail_subject = f"You're Invited to Join a Project in {organization_name}"
                url_link = f'{frontend_url}/register?invitation-token={Invitation_token}&email={to_email}&org={urllib.parse.quote(organization_name)}&name={Extra_info.get("name", "")}'
                description = 'Please register to join the project and organization.'

            # elif email_type == 'end_user':
            #     password = Extra_info.get('password', '<password>')
            #     mail_subject = f"You're Invited to Join {organization_name}"
            #     url_link = f'https://{org_subdomain}.{subdomain_frontend_url}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
            #     description = 'You have been invited as an end user.'

            if email_type == 'end_user':
                # Use frontend_url from Extra_info for end users
                frontend_url_for_end_user = Extra_info.get('frontend_url', f'https://{org_subdomain}.{subdomain_frontend_url}')
                url_link = f'{frontend_url_for_end_user}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
                mail_subject = f"You're Invited to Join {organization_name}"
                # Cache SSO configuration to avoid repeated queries
                sso_details = MicrosoftAppConfigSSO.objects.select_related().filter(organization_id=organization_id).first()
                is_sso_exists = (sso_details.is_sso_enabled and sso_details.require_sso_login) if sso_details else False

                message = render_to_string(
                    'end_user_invitation.html',
                    {'url_link': url_link, 'username': username, 'organization_name': organization_name, 'invited_by': invited_by, 'project_name': project_name, 'password': Extra_info.get('password', '<password>'), 'email_type': email_type, 'is_sso_exists': is_sso_exists},
                )
            elif email_type == 'Existing_user' and project_role == 'end_user':
                # Use end_user_invitation template for existing end users being assigned AI agents
                frontend_url_for_end_user = Extra_info.get('frontend_url', f'https://{org_subdomain}.{subdomain_frontend_url}')
                url_link = f'{frontend_url_for_end_user}/activate/?invitation-token={Invitation_token}&email={to_email}&organization-id={organization_id}'
                mail_subject = f"You're Invited to Join {organization_name}"

                message = render_to_string(
                    'end_user_invitation.html',
                    {
                        'url_link': url_link,
                        'username': username,
                        'organization_name': organization_name,
                        'invited_by': invited_by,
                        'project_name': project_name,
                        'password': None,  # No password for existing users
                        'email_type': email_type,
                    },
                )
            else:
                message = render_to_string(
                    'project_invitation.html',
                    {
                        'url_link': url_link,
                        'username': username,
                        'organization_name': organization_name,
                        'organization_role': organization_role,
                        'invited_by': invited_by,
                        'project_name': project_name,
                        'project_role': (project_role if project_role != 'agent user' else 'agent member'),
                        # 'description': description,
                        'email_type': email_type,
                    },
                )
        elif email_type.startswith('super_admin:'):
            email_type = email_type.split(':')[1]
            password = Extra_info.get('password', '')
            organization_name = Extra_info.get('organization_name', '<organization_name>')
            org_subdomain = Extra_info.get('org_subdoamin', '')
            plan = Extra_info.get('plan', '')

            if email_type == 'add_super_admin':
                mail_subject = 'Your Access to Ozoo Super Admin Portal'
                message = render_to_string(
                    'add_super_admin.html',
                    {
                        'username': username,
                        'user_email': to_email,
                        'password': password,
                    },
                )
            elif email_type == 'sa_add_customer':
                mail_subject = 'Your Organization Account on Ozoo is Ready'
                message = render_to_string(
                    'sa_add_customer.html',
                    {
                        'username': username,
                        'user_email': to_email,
                        'password': password,
                        'orgname': org_subdomain,
                        'plan': plan,
                        'organization_name': organization_name,
                    },
                )
        elif email_type.startswith('ticket'):
            ticket = Extra_info.get('ticket', '')
            phone_number = Extra_info.get('phone_number', '')
            org_name = Extra_info.get('org_name', '')
            email = Extra_info.get('email', '')
            mail_subject = 'Call Request from Ozoo User' if ticket.contact_type == 'call' else 'Plan Request from Ozoo User' if ticket.contact_type == 'plan_request' else 'New Message from Ozoo Contact Form'
            message = render_to_string(
                'ticket_template.html',
                {
                    'ticket': ticket,
                    'phone_number': phone_number,
                    'full_name': username,
                    'org_name': org_name,
                    'email': email,
                    'member_role': Extra_info.get('member_role', ''),
                    'plan_name': Extra_info.get('plan_name', ''),
                },
            )
        else:
            print('Email type not found')
            return False

        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        print('Email sent successfully............ ')
        return True

    except Exception as e:
        print(f'Failed to send email: {e}')
        print(traceback.format_exc())
        raise e
        return False


def SendUserEmailForPlans(template_name, mail_subject, to_email, email_type, description, username):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            str(template_name),
            {
                'email_type': email_type,
                'username': username,
                'description': description,
            },
        )

        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        return True
    except Exception as e:
        print(f'Failed to send email: {e}')
        return False


def SendUserEmailForPlansActivation(
    template_name,
    mail_subject,
    to_email,
    email_type,
    description,
    username,
    plan_name=None,
    plan_benifits=None,
    renewal_date=None,
):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            str(template_name),
            {
                'description': description,
                'email_type': email_type,
                'username': username,
                'plan_name': plan_name,
                'plan_benifits': plan_benifits,
                'renewal_date': renewal_date,
            },
        )

        email_message = EmailMessage(mail_subject, message, settings.EMAIL_HOST_USER, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        return True
    except Exception as e:
        print(f'Failed to send email: {e}')
        return False


def SendEmailForModelActivation(
    mail_subject,
    to_email,
    model_name,
    submission_date,
    username,
    organization_id,
    organization_name,
):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            str('model_configuration.html'),
            {
                'username': username,
                'submission_date': submission_date,
                'model_name': model_name,
                'user_email': to_email,
                'organization_id': organization_id,
                'organization_name': organization_name,
            },
        )

        email = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email.content_subtype = 'html'
        email.send()
        return True
    except Exception as e:
        print(f'Failed to send email: {e}')
        print(traceback.format_exc())
        return False


def SendUserEmailTomember(
    to_email,
    email_type,
    username=None,
    Extra_info=None,
):
    try:
        check_email_validity(to_email)
        # frontend_url = settings.FRONTEND_URL
        subdomain_frontend_url = settings.SUBDOMAIN_FRONTEND_URL
        message, mail_subject = '', ''

        if email_type.startswith('project_invitation:'):
            email_type = email_type.split(':')[1]
            organization_id = Extra_info.get('organization_id', '<organization_id>')
            organization_name = Extra_info.get('organization_name', '<organization_name>')
            organization_role = Extra_info.get('organization_role', '<organization_role>')
            invited_by = Extra_info.get('invited_by', '<invited_by>')
            # invitation_url = Extra_info.get('invitation_url', '<invitation_url>')
            token_param = Extra_info.get('token_param', '<token_param>')
            role = Extra_info.get('role', '<role>')
            projects_name = Extra_info.get('projects_name', '<projects_name>')
            org_subdomain = Extra_info.get('org_subdoamin', '')

            if email_type == 'Active_user':
                mail_subject = f"You're Invited to Join Agents in {organization_name}"
                url_link = f'https://{org_subdomain}.{subdomain_frontend_url}/verify-invitation-token/?invitation-token={token_param}&email={to_email}&organization-id={organization_id}'
                description = 'You have been assigned to a project within the organization.'
            else:
                raise ValueError("Invalid email type")

            # url_link = f'{frontend_url}/?invitation_tokens={token_param}'
            if 'organization' not in organization_name.lower():
                organization_name = organization_name + "'s Organization"

            message = render_to_string(
                'add_member_to_project_invite.html',
                {
                    'url_link': url_link,
                    'username': username,
                    'organization_name': organization_name,
                    'organization_role': organization_role,
                    'invited_by': invited_by,
                    'description': description,
                    'projects_name': projects_name,
                    'role': role,
                },
            )
        else:
            raise ValueError("Invalid email type")

        # Send the email
        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        print('Email sent successfully.')
        return True

    except Exception as e:
        print(f'Failed to send email: {e}')
        traceback.print_exc()
        raise e


def SendEmbedLink(
    to_email,
    embed_link,
    to_user_name,
    sender_name,
):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            str('send_embed_link.html'),
            {
                'developer_name': to_user_name,
                'sender_name': sender_name,
                'embed_link': embed_link,
            },
        )
        mail_subject = 'Embed Link for connecting with Project chatbot'
        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        print('Email sent successfully.')
    except Exception as e:
        print(f'Failed to send email: {e}')
        traceback.print_exc()
        raise e


def SendUrlLink(to_email, bot_url_link, to_user_name, sender_name, project_name):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            str('send_url_link.html'),
            {'developer_name': to_user_name, 'sender_name': sender_name, 'bot_url_link': bot_url_link, 'project_name': project_name},
        )
        mail_subject = 'Bot URL for connecting to Azure Bot'
        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        print('Email sent successfully.')
    except Exception as e:
        print(f'Failed to send email: {e}')
        traceback.print_exc()
        raise e


def send_lead_email(recipient_email, subject, lead_details, csv_file_path, agent_name, time_period):
    """
    Utility function to send lead notification emails using EmailMessage.

    Args:
        recipient_email (str): The email address of the recipient.
        subject (str): The subject of the email.
        lead_details (dict): A dictionary containing lead details.

    Returns:
        bool: True if the email was sent successfully, False otherwise.
    """
    try:
        check_email_validity(recipient_email)  # Validate email
        print("lead details", lead_details)

        # Ensure we have a list of leads
        leads = lead_details
        if not leads:
            print("No leads found to send email.")
            return False

        # Create dynamic HTML content for multiple leads
        message = render_to_string(
            'send_lead_notification.html',
            {"recipient_email": recipient_email, "leads": leads, "agent_name": agent_name, "time_period": time_period},  # Pass full list of leads to template
        )

        print("Generated Email Content:", message)

        # Create an EmailMessage instance
        email = EmailMessage(
            subject=subject,
            body=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        )
        email.content_subtype = 'html'  # Set content type to HTML

        with open(csv_file_path, 'rb') as f:
            email.attach(os.path.basename(csv_file_path), f.read(), 'text/csv')

        # Send the email
        email.send()
        print(f"Email successfully sent to {recipient_email}")
        return True

    except Exception as e:
        traceback.print_exc()
        print(f"Failed to send email to {recipient_email}: {str(e)}")
        return False


def send_end_user_invitation_email(recipient_email, subject, user_details, invitation_token, template_name='end_user_invitation.html'):
    """
    Utility function to send user invitation emails using EmailMessage.

    Args:
        recipient_email (str): The email address of the recipient.
        subject (str): The subject of the email.
        user_details (dict): A dictionary containing user details (name, email, role, etc.).
        invitation_token (str): The invitation token for account activation.
        template_name (str): The template to use for the email.

    Returns:
        bool: True if the email was sent successfully, False otherwise.
    """
    try:
        check_email_validity(recipient_email)  # Validate email
        print("User details for invitation:", user_details)

        # Create dynamic HTML content for user invitation
        message = render_to_string(
            template_name,
            {
                "recipient_email": recipient_email,
                "user_details": user_details,
                "invitation_token": invitation_token,
                "activation_link": f"{user_details.get('frontend_url', settings.FRONTEND_URL)}/activate?invitation_token={invitation_token}",
                "platform_name": getattr(settings, 'PLATFORM_NAME', 'Our Platform'),
            },
        )

        print("Generated Invitation Email Content:", message)

        # Create an EmailMessage instance
        email = EmailMessage(
            subject=subject,
            body=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient_email],
        )
        email.content_subtype = 'html'  # Set content type to HTML

        # Send the email
        email.send()
        print(f"Invitation email successfully sent to {recipient_email}")
        return True

    except Exception as e:
        traceback.print_exc()
        print(f"Failed to send invitation email to {recipient_email}: {str(e)}")
        return False


def send_project_added_notification(to_email, username, organization_name, projects_name, role, invited_by):
    try:
        check_email_validity(to_email)
        message = render_to_string(
            'project_added_notification.html',
            {
                'username': username,
                'organization_name': organization_name,
                'projects_name': projects_name,
                'role': role,
                'invited_by': invited_by,
            },
        )
        mail_subject = f'You have been added to projects in {organization_name}'
        email_message = EmailMessage(mail_subject, message, settings.DEFAULT_FROM_EMAIL, [to_email])
        email_message.content_subtype = 'html'
        email_message.send()
        print('Project added notification sent successfully.')
        return True
    except Exception as e:
        print(f'Failed to send project added notification: {e}')
        return False
