# signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from chatbot.models import ChatConversation, ChatMessage
from chatbot.utils import update_external_conversation


@receiver(post_save, sender=ChatConversation)
def broadcast_conversation_update(sender, instance, **kwargs):
    print(f'Conversation Signal Triggered:: {str(instance.id)}')  # todo: remove this
    if not instance.is_external or instance.status == '':
        return
    if instance.status in [ChatConversation.Status.COMPLETED, ChatConversation.Status.SESSION_OUT]:
        if instance.summary or instance.summary != '':
            channel_layer = get_channel_layer()
            async_to_sync(channel_layer.group_send)(
                f"live_conversation_{instance.id}",
                {
                    "type": "summary.generated",
                    "data": {
                        'conversation_id': str(instance.id),
                        'project_name': instance.project.name,
                        'project_id': str(instance.project.id),
                        'status': instance.get_status_display(),
                        'channel': instance.get_channel_display(),
                        'started_on': str(instance.created_at.isoformat()),
                        'ended_on': str(instance.updated_at.isoformat()) if instance.status != ChatConversation.Status.LIVE else None,
                        'summary': instance.summary,
                        'title': instance.conversation_name,
                        'sentiment': instance.sentiment,
                        'has_summary': True if instance.summary else False,
                    },
                },
            )
        else:
            update_external_conversation(conversation_id=instance.id, generate_summary=True)

        # return

    print(f'signal for conversation live: {instance.id}')
    channel_layer = get_channel_layer()
    if instance.project and instance.project.id:
        async_to_sync(channel_layer.group_send)(
            f"external_conversation_list_{instance.project.id}",
            {
                "type": "conversation.update",
                "data": {
                    "conversation_id": str(instance.id),
                    "username": instance.name_show,
                    "title": instance.conversation_name,
                    'started_on': instance.created_at.isoformat() if instance.created_at else None,
                    'last_active_on': instance.updated_at.isoformat() if instance.updated_at else None,
                    'summary': instance.summary,
                    "status": instance.get_status_display(),
                    "channel": instance.get_channel_display(),
                },
            },
        )


@receiver(post_save, sender=ChatMessage)
def broadcast_chat_message(sender, instance, **kwargs):
    print('signal for message live: start')
    if not hasattr(instance, 'conversation') or not instance.conversation.is_external:
        return
    print(f'signal for message live: {instance.id} end')
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"live_conversation_{instance.conversation.id}",
        {
            "type": "chat.message",
            "data": {
                "id": str(instance.id),
                "conversation_id": str(instance.conversation.id),
                "user_message": instance.user_message,
                "bot_message": instance.bot_message,
                "user_id": instance.user.pk,
                'created_at': str(instance.created_at),
                'is_liked': instance.is_liked,
                'is_disliked': instance.is_disliked,
            },
        },
    )
