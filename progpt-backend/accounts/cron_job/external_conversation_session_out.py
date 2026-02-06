from django.utils import timezone
from chatbot.models import ChatConversation


def external_conversation_timeout():
    try:
        timeout_threshold = timezone.now() - timezone.timedelta(hours=24)

        # Filter conversations that are external, live, and timed out
        all_timeout_conversations = ChatConversation.objects.filter(is_external=True, status=ChatConversation.Status.LIVE, updated_at__lt=timeout_threshold)

        for convo in all_timeout_conversations:
            convo.status = ChatConversation.Status.SESSION_OUT
            convo.updated_at = timezone.now()
            convo.save()  # Triggers post_save

        print(f"Successfully updated {all_timeout_conversations.count()} conversations.")

    except Exception as e:
        print(f'Error: (cron job) in external_conversation_timeout => {str(e)}')
