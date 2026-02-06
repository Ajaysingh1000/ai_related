# from django.db.models.signals import pre_save, post_save
# from django.dispatch import receiver
# from projects.models import EventLog


# @receiver(post_save, sender=EventLog)
# def update_eventlog_signal(sender, instance, **kwargs):
#     print("Signal triggered: Updating event_type to 'signal'")
#     import time
#     time.sleep(30)
#     for i in range(1000000):
#         pass
#     print("Signal triggered: Updating event_type to 'settings'")
#     if instance.event_type != 'settings':  # Prevent infinite recursion
#         instance.event_type = 'settings'
#     # else:
#     #     # Code to execute if an existing EventLog instance is updated
#     #     print(f"An event log has been updated: {instance}")
