from django.urls import path
from chatbot.apis import (
    GetChatResponse,
    ChatScreen,
    EmbedChatbotView,
    ConversationListView,
    EmbedChatResponse,
    RenameConversationView,
    ExportAllConversationView,
    ExportConversationView,
    DeleteConversationView,
    SaveExtraDataView,
    PageLogView,
    LikeMessage,
    EmbedLeads,
    Messages,
    SendEmbedLinkView,
    ExternalConversationApi,
    AllConversationList,
    AloudMessage,
    upload_attachment_file,
    delete_attachment_file
)


app_name = 'chatbot'

urlpatterns = [
    path('<uuid:conversation_id>', ChatScreen.as_view(), name='chat_scrren'),
    # path('save-extra-data/', save_extra_data, name='save_extra_data'),
    # path('chatbot/save_changes/',UpdateProjectSettings,name='project_settings'),
    path(
        'export-all-conversation/',
        ExportAllConversationView.as_view(),
        name='export_all',
    ),
    # path('rename-chat/',RenameChat),
    # path('export-all-conversation',ExportAllConversation, name='export_all'),
    path('rename-chat/<uuid:id>/', RenameConversationView.as_view(), name='rename-conversation'),
    path(
        'export-conversation/',
        ExportConversationView.as_view(),
        name='export_conversation',
    ),
    # path('delete-chat/', DeleteChat, name='delete_chat'),
    path('page-log/<uuid:id>/', PageLogView.as_view(), name='page-logs'),
    path('embed-response/', EmbedChatResponse.as_view(), name='embed-response'),
    path('embed-chatbot/<id>/', EmbedChatbotView.as_view(), name='embed-chatbot'),
    path('embed-chatbot/', EmbedChatbotView.as_view(), name='embed-chatbot'),
    path('response/', GetChatResponse.as_view(), name='chat-response'),
    # path('chatbot/save_changes/',UpdateProjectSettings,name='project_settings'),
    path(
        'delete-conversation/<uuid:id>/',
        DeleteConversationView.as_view(),
        name='delete_conversation',
    ),
    path(
        'conversation-list/<uuid:id>/',
        ConversationListView.as_view(),
        name='conversation_list',
    ),
    path('save-extra-data/', SaveExtraDataView.as_view(), name='save_extra_data'),
    path('api/messages/', Messages, name='Messages'),
    path('like-response/<uuid:chat_id>', LikeMessage.as_view(), name='like-message'),
    path('embed-leads/<project_id>/', EmbedLeads.as_view(), name='leads_list'),
    path('send-embed-link/', SendEmbedLinkView.as_view(), name='send-embed-link'),
    path('external-conversation/<uuid:conversation_id>/', ExternalConversationApi.as_view(), name='external-conversation'),
    path('all-conversation-list/<uuid:organization_id>/', AllConversationList.as_view(), name='all-conversation-list'),
    path('aloud/<message_id>/', AloudMessage.as_view(), name='chat-aloud'),
    path('upload-attachment-file/<uuid:organization_id>/<uuid:conversation_id>/', upload_attachment_file, name='upload-attachment-file'),
    path('delete-attachment-file/<uuid:organization_id>/<uuid:conversation_id>/<id>/', delete_attachment_file, name='delete-attachment-file')
]
