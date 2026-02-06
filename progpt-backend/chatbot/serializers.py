from rest_framework import serializers
from django.core import validators

from .models import ChatConversation, ChatMessage
from progpt_backend.utils import *
from projects.models import EventLog
from accounts.models import *

# from chatbot.models import LeadCollection


class UpdateProfileSerializers(serializers.Serializer):
    project_id = serializers.CharField()
    chat_id = serializers.IntegerField()


class ExportAllConversationSerializer(serializers.Serializer):
    id = serializers.CharField()


class RenameChatConversationSerializer(serializers.Serializer):
    new_name = serializers.CharField(max_length=255, required=True)

    def update(self, instance, validated_data):
        new_name = validated_data.get('new_name')
        instance.conversation_name = new_name
        instance.save()
        return instance


class RenameChatConversationSerializers(serializers.ModelSerializer):
    class Meta:
        model = ChatConversation
        fields = ['conversation_name']


class DeleteChatSerializers(serializers.Serializer):
    chat_id = serializers.CharField()
    project_id = serializers.CharField()


class ExtraDataSerializer(serializers.Serializer):
    jsonData = serializers.JSONField()

    def validate_jsonData(self, value):
        user_message = value.get('userMessage')
        project = value.get('project_id')
        if not user_message or not project:
            raise serializers.ValidationError('Missing required fields.')
        return value


class ExportConversationSerializers(serializers.Serializer):
    chat_id = serializers.UUIDField()
    id = serializers.UUIDField()


# class PageLogsMediaSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = Media
#         fields = ['id', 'media', 'status', 'updated_at']


class PageLogBodySerializer(serializers.Serializer):
    #  project_name=serializers.CharField()
    file_type = serializers.CharField()
    url_path = serializers.CharField()
    project_id = serializers.CharField()


class EventLogsModelSerializer(serializers.ModelSerializer):

    class Meta:
        model = EventLog
        fields = '__all__'


class OrganizationEventLogsModelSerializer(serializers.ModelSerializer):

    class Meta:
        model = EventLog
        fields = '__all__'


class NotUUIDserializer(serializers.Serializer):
    project_id = serializers.CharField()


class ChatMessageSerializer(serializers.ModelSerializer):
    project_id = serializers.CharField(required=False)

    class Meta:
        model = ChatMessage
        fields = '__all__'


class ChatConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatConversation
        fields = '__all__'


class EmbeddedWebsiteConfigSerializer(serializers.Serializer):
    url = serializers.URLField()
    width = serializers.IntegerField(required=False)
    height = serializers.IntegerField(required=False)
    width_type = serializers.CharField(required=False)
    height_type = serializers.CharField(required=False)
    web_position_x = serializers.IntegerField(required=False)
    web_position_y = serializers.IntegerField(required=False)
    is_sub_domain_enabled = serializers.BooleanField(required=False, default=False)


class EmbeddedMobileAppConfigSerializer(serializers.Serializer):
    app_name = serializers.CharField()
    width = serializers.IntegerField(required=False)
    height = serializers.IntegerField(required=False)
    width_type = serializers.CharField(required=False)
    height_type = serializers.CharField(required=False)
    mobile_position_x = serializers.IntegerField(required=False)
    mobile_position_y = serializers.IntegerField(required=False)


class EmbedChatbotSerializer(serializers.Serializer):
    id = serializers.CharField()
    width = serializers.IntegerField(required=False)
    width_type = serializers.CharField(required=False)
    height = serializers.IntegerField(required=False)
    height_type = serializers.CharField(required=False)
    is_collecting_leads = serializers.BooleanField(required=False)
    embedded_website = serializers.ListField(child=EmbeddedWebsiteConfigSerializer(), required=False, allow_empty=True)
    # old_url = serializers.URLField(required=False)
    mobile_height = serializers.IntegerField(required=False)
    mobile_width = serializers.IntegerField(required=False)
    mobile_apps = serializers.ListField(child=EmbeddedMobileAppConfigSerializer(), required=False, allow_empty=True)
    # app_name = serializers.CharField(required=False)
    web_position_x = serializers.IntegerField(required=False)
    web_position_y = serializers.IntegerField(required=False)
    mobile_position_x = serializers.IntegerField(required=False)
    mobile_position_y = serializers.IntegerField(required=False)
    action = serializers.ChoiceField(choices=['add', 'update', 'delete', 'get'], required=False, default='add')

    # url = serializers.URLField(required=False, allow_blank=True)


class LeadFormSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    name = serializers.CharField(required=True, allow_blank=False)
    phone_number = serializers.CharField(
        validators=[
            validators.MaxLengthValidator(15),
            validators.MinLengthValidator(10),
            validators.RegexValidator(r'^\d+$', 'Phone number should be numbers only.'),
        ]
    )


# class LeadCollectionSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = LeadCollection
#         fields = '__all__'


class SendEmbedLinkSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    embed_link = serializers.CharField(required=True)


class ExternalConversationStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ChatConversation.Status.values, required=True, error_messages={'invalid_choice': 'invalid status'})
    channel = serializers.ChoiceField(choices=ChatConversation.Channel.values, required=True, error_messages={'invalid_choice': 'invalid channel'})
