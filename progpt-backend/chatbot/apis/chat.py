import os
import re
import uuid
import traceback
import json
import ast
import mimetypes
from rest_framework.response import Response
from django.conf import settings
from rest_framework import status
from rest_framework.views import APIView
from datetime import datetime, timezone
from django.contrib.auth.models import User
from progpt_backend.utils import get_response_messages
from progpt_backend.common_langcain_qa import generate_custom_prompt, greeting, chat_langchain, generate_prompt, retrieval_qa_chain, get_response_from_db, CustomChatMessageHistory, handle_query, format_query_response
from django.db.models import Q
from chatbot.swagger import post_chat_schema, get_chat_screen
from chatbot.models import ChatUnanswered, ChatConversation, ChatMessage, Embedding_liked
from accounts.models import PlansAndFeature, Profile, OrganizationMember
from projects.models import Project, ProjectSetting, DataSource, ProjectMember, ApiKey, ProjectMcpBinding
from chatbot.serializers import ChatMessageSerializer
from progpt_backend.aws import S3
from langchain.prompts import ChatPromptTemplate
from langchain.prompts.chat import SystemMessagePromptTemplate
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication, BothPlatformAuthentication
from rest_framework.permissions import IsAuthenticated
from progpt_backend.enums import Platform, UserType

from progpt_backend.custom_authentication import ApiKeyAuthentication
from progpt_backend.custom_permissions import IsShareAuthenticated
from chatbot.apis.external_conversation import update_external_conversation
from progpt_backend.common_langraph import initiate_graph, ChatState
from progpt_backend.performance_logger import log, get_matrix_report
from rest_framework_simplejwt.authentication import JWTAuthentication

MESSAGES = get_response_messages()

s3_instance = S3()


class GetChatResponse(APIView):
    authentication_classes = [JWTAuthentication, ApiKeyAuthentication]
    permission_classes = [IsShareAuthenticated]

    @post_chat_schema
    def post(self, request):
        try:
            log(1, {"msg": "Start"})
            data = request.data
            # print('Data====>>>>>', data)
            serializer = ChatMessageSerializer(data=data, partial=True)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            project_id = serializer.validated_data.get('id')
            project_instance = Project.objects.get(id=project_id)
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)
            is_chat_shared = project_setting_instance.is_sharing_enabled
            is_user_project_member = False
            if not is_chat_shared and request.user.is_authenticated:
                is_member_of_project = ProjectMember.objects.filter(project_id=project_id, user=request.user.profile, invitation_accepted=True).exists()
                if not is_member_of_project:
                    return Response(
                        {
                            'error': 'You do not have permission to access this project',
                            'detail': 'User is not a member of the requested project',
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

            has_datasources = DataSource.objects.filter(project=project_instance).exists()
            has_mcp_enabled = ProjectMcpBinding.objects.filter(project=project_instance, is_enabled=True).exists()

            if not has_datasources and not has_mcp_enabled:
                return Response(
                    {'message': 'Knowledge base is empty. Please add data source to get response'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            users_email = project_instance.user.email
            not_uuid = project_id
            user_object = User.objects.get(email=users_email)
            bill_instance = Profile.objects.get(id=project_instance.organization.owner)
            plan = bill_instance.subscription
            max_content = plan.allowed_no_of_content
            max_queries = plan.allowed_no_of_queries
            if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and bill_instance.subscription.plan_name.name == 'free':
                bill_instance.is_plan_expired = True
                bill_instance.save()
                return Response(
                    {
                        'message': MESSAGES['chat.no-response'],
                        'unique_id': '',
                        'status': '403',
                        'toaster_msg': MESSAGES['plan-expired'],
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            elif int(max_content) < int(bill_instance.no_of_content) or int(max_queries) < int(bill_instance.no_of_queries):
                bill_instance.is_query_limit_expired = True
                bill_instance.is_plan_expired = True
                bill_instance.save()
                return Response(
                    {
                        'message': MESSAGES['chat.no-response'],
                        'unique_id': '',
                        'status': '500',
                        'toaster_msg': MESSAGES['chat.content-limit'] if int(max_content) < int(bill_instance.no_of_content) else MESSAGES['chat.query-limit'],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            elif bill_instance.is_plan_expired:
                return Response(
                    {
                        'message': MESSAGES['plan-expired'],
                        'unique_id': '',
                        'status': '403',
                        'toaster_msg': MESSAGES['plan-expired'],
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                user_experience_inst = project_setting_instance
                is_memory = user_experience_inst.is_memorization_enabled
            except Exception as e:
                # Redirect to the login screen if the project name does not exist
                return Response(
                    {
                        'message': MESSAGES['chat.no-response'],
                        'unique_id': '',
                        'status': '401',
                        'toaster_msg': MESSAGES['chat.user-not-found'],
                    },
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            user = request.user
            chat_history_session = None
            query = data.get('user_message')
            new_query = data.get('user_message')
            email = users_email
            conversation_id = data.get('conversation_id', '')
            if conversation_id:
                chat_history_session = conversation_id
            else:
                chat_history_session = uuid.uuid4()

            if conversation_id and ChatConversation.objects.filter(Q(id=conversation_id) & Q(status=ChatConversation.Status.SESSION_OUT)).exists():
                conversation_id = ''

            # New profile image URL variable
            profile_image_url = None

            if request.user.is_authenticated:
                user_object = User.objects.get(email=request.user.email)
                data = Profile.objects.get(user=user_object)
                conversation = ChatConversation.objects.filter(user=request.user).first()
                profile_image_url = conversation.profile_image_url if conversation else None
                name = request.user.get_full_name()
            else:
                name = ''
            greetings = [
                'hi',
                'hello',
                'hey',
                'hui',
                'hiiii',
                'hii',
                'hiii',
                'heyyy',
                'hola',
                'good morning',
                'good night',
                'good evening',
                'good day',
                'good afternoon',
            ]
            plan_details = bill_instance.subscription
            max_allowed_content = plan_details.allowed_no_of_content

            noContent_quest = len(query.split())
            max_queries = bill_instance.no_of_queries
            new_content_count = int(bill_instance.no_of_content) + noContent_quest
            if int(max_allowed_content) < new_content_count:
                expired_check = True
                limit_reached = True
                bill_instance.is_query_limit_expired = True
                bill_instance.no_of_content = new_content_count
                bill_instance.save()
            chat_history_session = None

            not_uuid = project_id
            datasource_instance = DataSource.objects.filter(project=project_instance, type=DataSource.Database).first()
            chat_response = {}
            chat_created_at = None
            # from progpt_backend.prompts import GREETINGS_PROMPT_TEMPLATE
            if datasource_instance:
                if query.lower().strip() in greetings:
                    custom_message = generate_custom_prompt(query, name, str(not_uuid), True)
                    qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
                    model_id = user_experience_inst.qa_model_id
                    if model_id in [12, 13]:
                        llm_chain = qa_chains.combine_docs_chain.llm_chain if is_memory else qa_chains.combine_documents_chain.llm_chain
                        chat_prompt = llm_chain.prompt
                        filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
                        new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
                        llm_chain.prompt = new_chat_prompt
                    chat_response = greeting(qa_chains, custom_message, str(not_uuid))
                else:
                    #  logic of database with updated response have to be put in here
                    db_response = get_response_from_db(query, datasource_instance.id, conversation_id, str(not_uuid))
                    try:
                        if isinstance(db_response, str):
                            db_response = ast.literal_eval(db_response)
                    except Exception:
                        pass
                    # Add new fields to the chat_response
                    chat_response['bot_message'] = db_response.get('bot_message', '')
                    chat_response['is_graph'] = db_response.get('is_graph', False)  # Check if a graph was generated
                    chat_response['sql_query'] = db_response.get('sql_query', '')
                    chat_response['csv_url'] = db_response.get('csv_url', '')
                    chat_response['is_csv'] = db_response.get('is_csv', False)

                    # If the graph was generated, include image_url and graph_data
                    if chat_response['is_graph']:
                        chat_response['image_url'] = db_response.get('image_url', '')
                        chat_response['graph_data'] = db_response.get('graph_data', {})
                    else:
                        # If no graph, make sure those fields are not included
                        chat_response['image_url'] = None
                        chat_response['graph_data'] = None
            else:
                # if query.lower().strip() in greetings:
                # custom_message = generate_custom_prompt(query, name, str(not_uuid), True)
                #     qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
                #     model_id = user_experience_inst.qa_model_id
                #     if model_id in [12, 13]:
                #         llm_chain = qa_chains.combine_documents_chain.llm_chain
                #         chat_prompt = llm_chain.prompt
                #         filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
                #         new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
                #         llm_chain.prompt = new_chat_prompt
                #     chat_response = greeting(qa_chains, custom_message, str(not_uuid))
                # else:
                # chat_response = handle_query(
                #     query=new_query,
                #     name=name,
                #     project_id=str(not_uuid),
                #     chat_history_session=chat_history_session,
                #     conversation_id=conversation_id
                # )
                data_sources = DataSource.objects.select_related('project').filter(project=project_instance)
                doc_descriptions = "\n\n".join([f"Document {i + 1}: {doc.summary}" for i, doc in enumerate(data_sources)])
                try:
                    log(2, {"msg": "offset work"})
                    response_state = initiate_graph().invoke({"query": query, "project_id": str(not_uuid), "name": name, "Description": doc_descriptions, "conversation_id": conversation_id})
                    log(3, {"msg": "complete response time"})
                    chat_response = format_query_response(response_text=response_state.get("answer"), ranked_docs=response_state.get("docs"))
                    log(4, {"msg": "formating function"})
                    if response_state.get("error"):
                        return Response({'error': 'Getting error in Response generation', 'error-details': response_state.get("error")}, status=status.HTTP_400_BAD_REQUEST)
                except Exception as e:
                    return Response({'error': 'Error in answer generation', 'error-details': str(e)}, status=status.HTTP_400_BAD_REQUEST)
                # chat_response['bot_message'] = response_state.get("answer")
                # elif user_experience_inst.custom_persona is not None and user_experience_inst.custom_persona.strip() != '' and not user_experience_inst.custom_persona.isspace():
                #     custom_message = generate_custom_prompt(query, name, str(not_uuid))
                #     qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
                #     model_id = user_experience_inst.qa_model_id
                #     if model_id in [12, 13]:
                #         llm_chain = qa_chains.combine_documents_chain.llm_chain
                #         chat_prompt = llm_chain.prompt
                #         filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
                #         new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
                #         llm_chain.prompt = new_chat_prompt
                #     chat_response = chat_langchain(qa_chains, custom_message, str(not_uuid), new_query)
                # else:
                #     custom_message = generate_prompt(str(not_uuid))
                #     qa_chains = retrieval_qa_chain(chat_history_session, custom_message, str(not_uuid))
                #     chat_response = chat_langchain(qa_chains, query, str(not_uuid), new_query)
            project = Project.objects.get(id=str(not_uuid))

            # Check if authenticated via JWTAuthentication or Custom ApiKeyAuthentication
            if request.user.is_authenticated and not (hasattr(request, 'auth') and isinstance(request.auth, ApiKey)):
                if conversation_id:
                    conversation = ChatConversation.objects.get(id=conversation_id)
                else:
                    if plan_details.allowed_no_of_conversations <= bill_instance.no_of_conversations:
                        return Response(
                            {
                                'message': MESSAGES['chat.no-response'],
                                'toaster_msg': MESSAGES['chat.conversation-limit'],
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    conversation = ChatConversation.objects.create(
                        user=request.user,
                        conversation_name=query,
                        project=project,
                        name_show=request.user.get_full_name(),
                        profile_image_url=profile_image_url,
                    )
                    conversation_id = conversation.id  # Get the conversation ID
                    conversation_name = conversation.conversation_name
                    new_id = conversation_id
                    new_conversation_id = new_id
                    bill_instance.no_of_conversations += 1
                    bill_instance.save(update_fields=['no_of_conversations'])

            else:
                if conversation_id:
                    conversation = ChatConversation.objects.get(id=conversation_id)
                    conversation_id = conversation.id

                else:
                    if plan_details.allowed_no_of_conversations <= bill_instance.no_of_conversations:
                        return Response(
                            {
                                'message': MESSAGES['chat.no-response'],
                                'toaster_msg': MESSAGES['chat.conversation-limit'],
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    # conversation_name = 'Anonymous'
                    user_instance = User.objects.get(email=users_email)
                    conversation = ChatConversation.objects.create(user=user_instance, conversation_name=query, project=project, name_show='Anonymous', channel=ChatConversation.Channel.CHAT_PAGE)
                    conversation_id = conversation.id
                    bill_instance.no_of_conversations += 1
                    bill_instance.save(update_fields=['no_of_conversations'])
                # request.session['latest_conversation'] = conversation_id
                new_conversation_id = conversation_id
            try:

                if isinstance(chat_response, str):
                    try:
                        filtered_chat_response = chat_response.replace("'", '"').replace("False", "false").replace("None", "null")
                        if not isinstance(filtered_chat_response, dict):
                            chat_response = json.loads(chat_response)
                    except Exception as e:
                        if not isinstance(filtered_chat_response, dict):
                            chat_response = ast.literal_eval(chat_response)
                        pass

                identity_value = Project.objects.get(id=not_uuid)
                # user_experience_data = ProjectSetting.objects.get(project=identity_value)

                # citation_value = identity_value.citation
                # citation_view = user_experience_data.citation_view
                # file_extension = os.path.splitext(chat_response['citation'])[1]
                response_pattern = re.compile(
                    r"(I'm sorry, but I could not find the answer in the provided documents(?: about .*?)?\.|"
                    r"Based on the provided context, there is no specific information available to answer this question(?: about .*?)?\.|"
                    r"There is insufficient data in the documents to provide a proper response(?: about .*?)?\."
                    r"|I'm sorry, but .* your question\.|"
                    r"I don't know (the answer to your question|the answer)\.|"
                    r"I'm sorry, but I am an AI language model and I cannot assist with .*|"
                    r"There is no information related to .*|"
                    r"Sorry, I can't find the related information\.|"
                    r"Based on the provided context, there is no specific mention of .*|"
                    r"I don't have access to .*|"
                    r"I'm sorry, but I couldn't find any information in the provided context about .*|"
                    r"I don't have enough information to .*|"
                    r"I don't have any information about .*|"
                    r"I don't understand your question\. Can you please provide more information or clarify what you are asking\?|"
                    r"I don't know\..*|"
                    r"I don't know the answer to that question\.|"
                    r"I'm sorry, but the provided context does not contain any information related to .*|"
                    r"I don't know the answer to your question as it is not clear. Can you please provide more information or clarify your query\?|"
                    r"I'm sorry, .*)",
                    re.IGNORECASE,
                )

                #  if file_extension.lower() == '.pdf':
                try:
                    data_source_id = chat_response.get('data_source_id', '')
                    data_instance = DataSource.objects.get(id=data_source_id)
                    data_source_type = data_instance.type
                    if data_instance.type == DataSource.Uploads:
                        source = os.path.basename(chat_response['citation'])
                        mime_type, _ = mimetypes.guess_type(source)
                        profile_path = s3_instance.presigned_url(f'{project_id}/{source}', 'projects', 'inline', mime_type)
                        chat_response['file_name'] = source
                        chat_response['file_url'] = profile_path
                    else:
                        chat_response['file_name'] = chat_response['citation']
                        chat_response['file_url'] = chat_response['citation']
                except Exception as e:
                    data_source_type = None
                    chat_response['citation'] = None
                    chat_response['data_source_id'] = None
                # if os.path.exists(path_file) and check.split('-:::-')[0] == project_id:
                #     chat_response['citation'] = 'Admin'

                # Check for a failure message in the bot's response
                bot_message = chat_response.get('bot_message', '')
                if response_pattern.search(bot_message):
                    chat_response["citation"] = ""
                    chat_response["file_name"] = ""
                    chat_response["file_url"] = ""
                    chat_response["score"] = None

                if request.user.is_authenticated:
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
                            'page': chat_response.get('page', []),
                            'row': chat_response.get('row', []),
                            'page_name': chat_response.get('page_name', []),
                        },
                        user=request.user,
                    )
                else:
                    user_instance = User.objects.get(email=users_email)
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
                            'page': chat_response.get('page', []),
                            'row': chat_response.get('row', []),
                            'page_name': chat_response.get('page_name', []),
                        },
                        user=user_instance,
                    )
                conversation.status = ChatConversation.Status.LIVE
                conversation.updated_at = chats.created_at
                conversation.save()

                chats.save()
                chat_created_at = getattr(chats, 'created_at', '')
                response_message = chat_response['bot_message']
                chat_response['chat_message_id'] = chats.id
                if response_pattern.search(response_message):
                    unanswered_instance = ChatUnanswered()
                    unanswered_instance.project = identity_value.id
                    unanswered_instance.question = query
                    unanswered_instance.save()

            except Exception as e:
                print('Error:', str(e))

            str2 = f'postgresql://{settings.DATABASE_USER}:{settings.DATABASE_PASSWORD}@{settings.DATABASE_HOST}:{settings.DATABASE_PORT}/{settings.DATABASE_NAME_HISTORY}'
            db = CustomChatMessageHistory(
                session_id=str(chat_history_session),
                connection_string=str2,
                table_name='message_store',
            )
            new_session_id = conversation_id
            db.update_session_id(new_session_id)
            ans = chat_response['bot_message']
            noContent = len(ans.split()) + len(query.split())
            # noContent_ans = len(ans.replace(' ', ''))
            # users_email=request.user.email
            user_instance = User.objects.get(email=users_email)
            bill_instance = Profile.objects.get(user=user_instance)

            bill_instance.no_of_content = int(bill_instance.no_of_content) + noContent
            bill_instance.no_of_queries = int(bill_instance.no_of_queries) + 1

            plan = bill_instance.subscription
            # plan_instance = PlansAndFeature.objects.get(id=plan.id)
            max_content = plan.allowed_no_of_content
            max_queries = plan.allowed_no_of_queries

            if int(max_content) < int(bill_instance.no_of_content) or int(max_queries) < int(bill_instance.no_of_queries):
                bill_instance.is_query_limit_expired = True
                bill_instance.is_plan_expired = True
                bill_instance.save()
                return Response(
                    {
                        'message': MESSAGES['chat.no-response'],
                        'unique_id': '',
                        'status': '500',
                        'toaster_msg': MESSAGES['chat.content-limit'] if int(max_content) < int(bill_instance.no_of_content) else MESSAGES['chat.query-limit'],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            else:
                bill_instance.save()
            if chat_response.get('is_graph', False):
                image_url = chat_response.get('image_url', '')
                if image_url:
                    mime_type, _ = mimetypes.guess_type(image_url)
                    profile_path = s3_instance.presigned_url(image_url, 'projects', 'inline', mime_type)
                    chat_response['image_url'] = profile_path
                else:
                    chat_response['image_url'] = ''
            if chat_response.get('is_csv', False):
                image_url = chat_response.get('csv_url', '')
                if image_url:
                    mime_type, _ = mimetypes.guess_type(image_url)
                    profile_path = s3_instance.presigned_url(image_url, 'projects', 'inline', mime_type)
                    chat_response['csv_url'] = profile_path
                else:
                    chat_response['csv_url'] = ''

            project_setting_instance.content_count += noContent
            project_setting_instance.save()

            log(5, {"msg": "post offset"})
            matrix_report = get_matrix_report()
            print(matrix_report)
            if data_source_type in [DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
                chat_response.pop('citation', None)
            return Response(
                {
                    'id': chat_response.get('chat_message_id', ''),
                    'bot_message': chat_response,
                    'conversation_id': conversation_id,
                    'created_at': chat_created_at,
                    'profile_image_url': profile_image_url,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': 'Getting error in Response generation', 'error-details': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ChatScreen(APIView):
    """
    View for retrieving chat conversation details.
    Supports two platforms:
    - Main Platform: Organization owners/admins/users, Project admins/users
    - End User Platform: End users who can only see their own conversations

    Supports two conversation types:
    - Project Conversations: Belong to a specific project
    - Global Conversations: Search across multiple allowed projects (no project FK)
    """

    authentication_classes = [BothPlatformAuthentication]

    def get_brand_settings(self, project_instance):
        """Extract branding and UI settings from project."""
        project_setting_instance = ProjectSetting.objects.get(project=project_instance)

        def extract_media_path(full_path):
            """Extract relative path after /media/"""
            if not full_path:
                return None
            static_keyword = '/media/'
            static_index = full_path.find(static_keyword)
            if static_index != -1:
                return full_path[static_index + len(static_keyword) :]
            return None

        return {
            'logo': extract_media_path(project_setting_instance.logo_image_url),
            'background': extract_media_path(project_setting_instance.background_image_url),
            'color': project_setting_instance.theme_color,
            'prompt': project_setting_instance.custom_prompt,
            'branding_enabled': project_setting_instance.is_progpt_branding_enabled,
            'citation_view': project_setting_instance.citation_view_type,
            'sharing_enabled': project_setting_instance.is_sharing_enabled,
        }

    def process_chat_messages(self, chats, project_id):
        """Process chat messages and generate presigned URLs for media content."""
        if not chats:
            return []

        updated_chat_list = []
        for chat in list(chats.values()):
            bot_message = chat.get('bot_message')
            if not bot_message:
                continue

            try:
                bot_message_dict = ast.literal_eval(bot_message)

                # Process image URL
                image_url = bot_message_dict.get('image_url', '')
                if image_url:
                    mime_type, _ = mimetypes.guess_type(image_url)
                    bot_message_dict['image_url'] = s3_instance.presigned_url(image_url, 'projects', 'inline', mime_type)
                else:
                    bot_message_dict['image_url'] = ''

                # Process CSV URL
                csv_url = bot_message_dict.get('csv_url', '')
                if csv_url:
                    mime_type, _ = mimetypes.guess_type(csv_url)
                    bot_message_dict['csv_url'] = s3_instance.presigned_url(csv_url, 'projects', 'inline', mime_type)
                else:
                    bot_message_dict['csv_url'] = ''

                # Process data source citations
                data_source_id = bot_message_dict.get('data_source_id', '')
                if data_source_id:
                    try:
                        data_instance = DataSource.objects.get(id=data_source_id)

                        if data_instance.type == DataSource.Uploads:
                            source = os.path.basename(bot_message_dict.get('citation', ''))
                            mime_type, _ = mimetypes.guess_type(source)
                            file_url = s3_instance.presigned_url(f'{project_id}/{source}', 'projects', 'inline', mime_type)
                            bot_message_dict['file_name'] = source
                            bot_message_dict['file_url'] = file_url

                            # Regenerate file_url for pages in the page array
                            if 'page' in bot_message_dict and bot_message_dict['page']:
                                for page_item in bot_message_dict['page']:
                                    if 'source' in page_item:
                                        source = os.path.basename(page_item['source'])
                                        mime_type, _ = mimetypes.guess_type(source)
                                        page_item['file_url'] = s3_instance.presigned_url(f'{project_id}/{source}', 'projects', 'inline', mime_type)
                        else:
                            bot_message_dict['file_name'] = bot_message_dict.get('citation', '')
                            bot_message_dict['file_url'] = bot_message_dict.get('citation', '')

                        # Clear citation for cloud storage types
                        if data_instance.type in [DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
                            bot_message_dict['citation'] = None
                    except DataSource.DoesNotExist:
                        bot_message_dict['citation'] = None

                # Process attachment URLs
                attachment_urls = chat.get('attachment_urls', [])
                if attachment_urls:
                    presigned_attachments = []
                    for attachment_url in attachment_urls:
                        filename = os.path.basename(attachment_url)
                        mime_type, _ = mimetypes.guess_type(filename)
                        # presigned_url = s3_instance.presigned_url(attachment_url, '', 'inline', mime_type)
                        presigned_url = s3_instance.presigned_url(profile_img=None, filepath=None, content_disposition='inline', content_type=mime_type, key=attachment_url)

                        presigned_attachments.append({'url': presigned_url, 'filename': filename})
                    chat['attachment_urls'] = presigned_attachments
                else:
                    chat['attachment_urls'] = []

                chat['bot_message'] = bot_message_dict
                updated_chat_list.append(chat)
            except Exception as e:
                print(f"Error processing chat message: {str(e)}")
                continue

        return updated_chat_list

    def get_user_profile_info(self, user):
        """Get user profile information including profile image."""
        try:
            user_instance = User.objects.get(email=user.email)
            profile = Profile.objects.get(user=user_instance)

            profile_img = profile.profile_image_url
            if profile_img:
                static_keyword = '/media/'
                static_index = profile_img.find(static_keyword)
                if static_index != -1:
                    profile_path = profile_img[static_index + len(static_keyword) :]
                else:
                    profile_path = None
            else:
                profile_path = None

            return {
                'profile_path': profile_path,
                'profile': profile,
                'username_initial': user.username[0].upper() if user.username else 'U',
            }
        except (User.DoesNotExist, Profile.DoesNotExist):
            return {
                'profile_path': None,
                'profile': None,
                'username_initial': 'U',
            }

    def handle_anonymous_access(self, conversation_instance, project_instance):
        """Handle access for anonymous users (shared links)."""
        project_setting_instance = ProjectSetting.objects.get(project=project_instance)

        # Check if sharing is enabled
        is_share_allowed = conversation_instance.is_share_enabled or project_setting_instance.is_sharing_enabled

        if not is_share_allowed:
            return False, Response({'error': 'Sharing is not enabled for this conversation'}, status=status.HTTP_403_FORBIDDEN)

        return True, None

    def handle_enduser_platform_access(self, request, conversation_instance):
        """
        Handle access for End User Platform.
        End users can ONLY see their own conversations (both global and project-specific).
        """
        if not request.user.is_authenticated:
            return False, Response({'error': 'Authentication required for end user platform'}, status=status.HTTP_401_UNAUTHORIZED)

        # Check if conversation belongs to the requesting user
        if conversation_instance.user.id != request.user.id:
            return False, Response({'error': 'You can only access your own conversations'}, status=status.HTTP_403_FORBIDDEN)

        return True, None

    def handle_main_platform_access(self, request, conversation_instance, organization_id):
        """
        Handle access for Main Platform.

        Access Rules:
        - Organization Owner/Admin: Can see ALL conversations (global and project-specific)
        - Project Admin/User: Can see conversations from their assigned projects only
        - Users: Based on their project memberships

        For Global Conversations (conversation.project is None):
        - Only Organization Owner/Admin can access

        For Project Conversations:
        - Organization Owner/Admin can access
        - Project members (if invitation_accepted=True) can access
        """
        if not request.user.is_authenticated:
            return False, Response({'error': 'Authentication required'}, status=status.HTTP_401_UNAUTHORIZED)

        # Check if user is Organization Owner or Admin
        org_member = OrganizationMember.objects.filter(organization_id=organization_id, user=request.user.profile, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN], invitation_accepted=True).first()

        if org_member:
            # Org owners and admins can see everything
            return True, None

        # For non-admin users, check based on conversation type
        if conversation_instance.project is None:
            # Global conversation - only org owners/admins can access
            return False, Response({'error': 'Only organization owners and admins can access global conversations'}, status=status.HTTP_403_FORBIDDEN)
        else:
            # Project-specific conversation - check project membership
            is_project_member = ProjectMember.objects.filter(project=conversation_instance.project, user=request.user.profile, invitation_accepted=True).exists()

            if not is_project_member:
                return False, Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)

            return True, None

    def get_display_project(self, conversation_instance, organization_id):
        """
        Get the project to use for branding/display purposes.

        For project conversations: Use the conversation's project
        For global conversations: Use the first project in the organization
        """
        if conversation_instance.project:
            return conversation_instance.project

        # For global conversations, get any project from the organization for branding
        project_instance = Project.objects.filter(organization_id=organization_id).first()

        if not project_instance:
            raise ValueError('No project found in organization')

        return project_instance

    def build_response_context(self, conversation_instance, project_instance, chats, request, user_info, brand_settings):
        """Build the response context dictionary."""
        user_instance = User.objects.get(email=project_instance.user.email)
        bill_instance = Profile.objects.get(user=user_instance)
        plan = bill_instance.subscription
        # Add conversation info to context instead of duplicating in each chat
        conversation_info = {
            "conversation_id": str(conversation_instance.id),
            "project_name": str(conversation_instance.project.name) if conversation_instance.project else 'Global',
            "project_id": str(conversation_instance.project.id) if conversation_instance.project is not None else conversation_instance.id,
            "status": conversation_instance.status.capitalize(),
            "channel": conversation_instance.channel,
            "started_on": str(conversation_instance.created_at.isoformat()),
            "ended_on": str(conversation_instance.updated_at.isoformat()) if conversation_instance.status != ChatConversation.Status.LIVE else None,
            "summary": conversation_instance.summary,
            "title": conversation_instance.conversation_name,
            "sentiment": conversation_instance.sentiment,
            "has_summary": True if conversation_instance.summary else False,
        }

        context = {
            'project_title': str(project_instance.id),
            'conversation_info': conversation_info,
            'user': request.user.username if request.user.is_authenticated else 'Anonymous',
            'chats': chats,
            'id': str(conversation_instance.id),
            'brand_logo': brand_settings['logo'],
            'brand_color': brand_settings['color'],
            'back_img': brand_settings['background'],
            'prompt': brand_settings['prompt'],
            'icon': user_info['show_icon'],
            'enable': user_info['enable_data'],
            'is_anonymous': user_info['is_anonymous'],
            'request_user': project_instance.user.id,
            'get_name': user_info['get_name'],
            'branding': brand_settings['branding_enabled'],
            'citation_view': brand_settings['citation_view'],
            'profile': user_info['profile_path'],
            'bool_learn_info': plan.can_learn_info,
            'is_expired': bill_instance.is_plan_expired,
            'query_reached': bill_instance.is_query_limit_expired,
            'MEDIA_URL': settings.MEDIA_URL,
            'enable_share_msg': MESSAGES['setting.enable-share'],
            'link_copy': MESSAGES['setting.link-copy'],
            'query_reached_msg': MESSAGES['chat.query-limit'],
            'plan_expired_msg': MESSAGES['plan-expired'],
            'conversation_type': 'global' if conversation_instance.project is None else 'project',
        }

        return context

    def get(self, request, conversation_id):
        """
        Main GET method to retrieve conversation details.

        Flow:
        1. Get conversation and check if it exists
        2. Determine platform (enduser vs main platform)
        3. Apply appropriate access control
        4. Get project for branding (conversation.project or any org project)
        5. Process and return data
        """
        try:
            # Get conversation with related data
            conversation_instance = ChatConversation.objects.select_related('organization', 'project', 'user').get(id=conversation_id)

            organization_id = conversation_instance.organization.pk

            # Get platform from JWT token (set during login)
            platform = getattr(request.user, 'platform', None) if request.user.is_authenticated else None

            # CASE 1: Anonymous User (Shared Links)
            if not request.user.is_authenticated:
                # Anonymous users need a project for shared access
                if not conversation_instance.project:
                    return Response({'error': 'This conversation cannot be shared'}, status=status.HTTP_403_FORBIDDEN)

                project_instance = conversation_instance.project
                has_access, error_response = self.handle_anonymous_access(conversation_instance, project_instance)

                if not has_access:
                    return error_response

                user_info = {
                    'show_icon': 'no',
                    'enable_data': 'yes',
                    'is_anonymous': 'yes',
                    'profile_path': None,
                    'get_name': 'AN',
                }

            # CASE 2: End User Platform
            elif platform == Platform.ENDUSER:
                # End users can only see their own conversations
                has_access, error_response = self.handle_enduser_platform_access(request, conversation_instance)

                if not has_access:
                    return error_response

                # Get project for display
                try:
                    project_instance = self.get_display_project(conversation_instance, organization_id)
                except ValueError as e:
                    return Response({'error': str(e)}, status=status.HTTP_404_NOT_FOUND)

                # Get user profile
                user_profile = self.get_user_profile_info(request.user)
                user_info = {
                    'show_icon': 'yes',
                    'enable_data': False,
                    'is_anonymous': 'no',
                    'profile_path': user_profile['profile_path'],
                    'get_name': user_profile['username_initial'],
                }

            # CASE 3: Main Platform (Org Owner/Admin/User, Project Admin/User)
            else:
                has_access, error_response = self.handle_main_platform_access(request, conversation_instance, organization_id)

                if not has_access:
                    return error_response

                # Get project for display
                try:
                    project_instance = self.get_display_project(conversation_instance, organization_id)
                except ValueError as e:
                    return Response({'error': str(e)}, status=status.HTTP_404_NOT_FOUND)

                # Get user profile
                user_profile = self.get_user_profile_info(request.user)

                # Determine if user owns the project or is a member
                is_project_owner = project_instance.user.email == request.user.email
                is_project_member = ProjectMember.objects.filter(project=project_instance, user=request.user.profile, invitation_accepted=True).exists()

                # Check if user is org owner/admin
                is_org_admin = OrganizationMember.objects.filter(organization_id=organization_id, user=request.user.profile, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN]).exists()

                if is_project_owner or is_project_member or is_org_admin:
                    brand_settings = self.get_brand_settings(project_instance)
                    user_info = {
                        'show_icon': 'yes',
                        'enable_data': brand_settings['sharing_enabled'],
                        'is_anonymous': 'no',
                        'profile_path': user_profile['profile_path'],
                        'get_name': user_profile['username_initial'],
                    }
                else:
                    # Should not reach here due to access checks, but handle gracefully
                    return Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)

            # Get branding settings
            brand_settings = self.get_brand_settings(project_instance)

            # Get and process chat messages
            chats = ChatMessage.objects.filter(conversation__id=conversation_id).order_by('created_at')

            updated_chat_list = self.process_chat_messages(chats, project_instance.id)

            # Build and return response
            context = self.build_response_context(conversation_instance, project_instance, updated_chat_list, request, user_info, brand_settings)

            return Response(context, status=status.HTTP_200_OK)

        except ChatConversation.DoesNotExist:
            return Response({'error': 'Conversation not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            # Log the full error for debugging
            print(f"Error in ChatScreen.get: {str(e)}")
            print(traceback.format_exc())
            return Response({'error': f'An error occurred: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)
