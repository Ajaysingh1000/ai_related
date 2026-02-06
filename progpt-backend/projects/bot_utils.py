from progpt_backend.common_langcain_qa import format_query_response
from chatbot.models import ChatConversation, ChatMessage
from projects.models import Project
from django.contrib.auth.models import User
from datetime import datetime
import uuid
from accounts.models import Profile
from progpt_backend.common_langraph import initiate_graph
from projects.models import DataSource


def generate_uuid_from_string(conversation_id_str: str) -> uuid.UUID:
    """Generate a UUID from a given string using a namespace UUID."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, conversation_id_str)


def handle_chat_response(data, **kwargs):
    from_channel = kwargs.pop('channel', None)
    project_id = data.get('id')

    project_instance = Project.objects.get(id=project_id)
    user = User.objects.get(email=project_instance.user.email)

    query = data.get('user_message')
    channel_conversation_id = data.get('conversation_id')
    user_display_name = data.get('user_name', 'Anonymous')

    data_sources = DataSource.objects.select_related('project').filter(project=project_instance)
    doc_descriptions = "\n\n".join([f"Document {i + 1}: {doc.summary}" for i, doc in enumerate(data_sources)])

    response_state = initiate_graph().invoke(
        {
            "query": query,
            "project_id": str(project_instance.id),
            "name": "",
            "Description": doc_descriptions,
            "conversation_id": str(channel_conversation_id),
        }
    )
    chat_response = format_query_response(
        response_text=response_state.get("answer"),
        ranked_docs=response_state.get("docs"),
    )

    conversation = (
        ChatConversation.objects.filter(
            channel_conversation_id=channel_conversation_id,
            user=user,
            project=project_instance,
            status=ChatConversation.Status.LIVE,
        )
        .order_by('-updated_at')
        .first()
    )

    bill_instance = Profile.objects.get(id=project_instance.organization.owner)

    if not conversation:
        if bill_instance.subscription.allowed_no_of_conversations <= bill_instance.no_of_conversations:
            return {"bot_message": ("You have reached the maximum number of conversations " "allowed in the subscription plan.")}

        conversation = ChatConversation.objects.create(
            channel_conversation_id=channel_conversation_id,
            project=project_instance,
            user=user,
            name_show=user_display_name,
            conversation_name=query,
            created_at=datetime.now(),
            channel=from_channel,
            status=ChatConversation.Status.LIVE,
            is_external=True,
        )

        bill_instance.no_of_conversations += 1
        bill_instance.save(update_fields=['no_of_conversations'])

    chats = ChatMessage(
        conversation=conversation,
        user_message=query,
        bot_message={
            'bot_message': chat_response.get('bot_message', ''),
            'citation': chat_response.get('citation', ''),
            'data_source_id': chat_response.get('data_source_id', ''),
            'is_graph': chat_response.get('is_graph', False),
            'sql_query': chat_response.get('sql_query', ''),
            'csv_url': chat_response.get('csv_url', ''),
            'is_csv': chat_response.get('is_csv', False),
            'image_url': chat_response.get('image_url', ''),
            'graph_data': chat_response.get('graph_data', {}),
        },
        user=user,
    )

    chats.save()

    conversation.updated_at = chats.created_at
    conversation.save(update_fields=['updated_at'])

    return chat_response
