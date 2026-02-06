import uuid

from django.contrib.auth.models import User
from django.dispatch import receiver
from django.db.models.signals import post_save, post_delete
from django.utils import timezone
from django.db.models.signals import pre_save
from .models import Profile, Organization, PlansAndFeature
from .models import MicrosoftAppConfigSSOUser


# @receiver(post_save, sender=User)
# def create_additional_users(sender, instance, created, **kwargs):
#     if created:
#         if instance.is_active:
#             auth_token = str(uuid.uuid4())
#             # Create first additional user
#             Profile.objects.create(
#                 user=instance,
#                 email=instance.email,
#                 username=instance.first_name,
#                 created_at=timezone.now(),
#             )


# @receiver(pre_save, sender=Profile)
# def update_organization_model_status_on_profile_save(sender, instance, **kwargs):
#     if instance.pk:
#         old_profile = Profile.objects.get(pk=instance.pk)
#         if old_profile.subscription and old_profile.subscription != instance.subscription:
#             try:
#                 organization = Organization.objects.get(owner=old_profile.id)
#                 plan_details = instance.subscription
#                 plan_name = plan_details.plan_name.name

#                 model_list = organization.model_status
#                 if plan_name in ['standard', 'premium', 'enterprise']:
#                     #  Change "not_requested" to "disabled"
#                     for key, value in model_list.items():
#                         if value in ("not_requested", "requested"):
#                             model_list[key] = "enabled"

#                 elif plan_name == "free":
#                     model_list = {key: ("enabled" if key == "20" else "enabled" if key == "21" else "not_requested") for key in model_list.keys()}

#                 organization.model_status = model_list
#                 organization.save()

#             except Exception as e:
#                 pass


# @receiver(post_delete, sender=MicrosoftAppConfigSSOUser)
# def delete_linked_user(sender, instance, **kwargs):
#     user = instance.user
#     if user:
#         user.delete()
