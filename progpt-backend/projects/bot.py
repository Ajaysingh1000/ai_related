import os
import sys
import html
import json
import requests
import traceback
from datetime import datetime
from projects.models import Project
from asgiref.sync import sync_to_async, async_to_sync
from django.contrib.auth.models import User
from botbuilder.core import (
    ActivityHandler,
    BotFrameworkAdapter,
    BotFrameworkAdapterSettings,
    MessageFactory,
    TurnContext,
)
from urllib.parse import unquote
from chatbot.models import TeamsConversationState, ChatConversation
from .models import ChatBotConfiguration
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from botbuilder.schema import Activity, ActivityTypes, ChannelAccount
from progpt_backend.utils import decrypt_data
from projects.bot_utils import generate_uuid_from_string, handle_chat_response
from channels.db import database_sync_to_async


class EchoBot(ActivityHandler):
    def __init__(self):
        super().__init__()

    async def on_members_added_activity(
        self,
        members_added: [ChannelAccount],
        turn_context: TurnContext,
    ):  # type: ignore
        for member in members_added:
            if member.id != turn_context.activity.recipient.id:
                await turn_context.send_activity("Hey! How can I assist you today?")

    async def on_message_activity(self, turn_context: TurnContext):
        message = html.unescape(unquote(str(turn_context.activity.text).strip()))
        project_id = turn_context.activity.channel_data.get('project_id')
        user_name = turn_context.activity.channel_data.get('user_name')
        conversation = turn_context.activity.conversation
        typing_activity = Activity(type=ActivityTypes.typing)
        await turn_context.send_activity(typing_activity)
        conversation_id = generate_uuid_from_string(conversation.id[2:])

        data = {
            'conversation_id': conversation_id,
            "id": project_id,
            'user_message': message,
            'user_name': user_name,
        }
        try:
            result = await database_sync_to_async(handle_chat_response)(
                data,
                channel=ChatConversation.Channel.TEAMS,
            )
            formatted_message = f"{result['bot_message']}"
            await turn_context.send_activity(MessageFactory.text(formatted_message))

        except Exception as e:
            print(f"Error in on_message_activity: {e}")
            traceback.print_exc(file=sys.stdout)
            await turn_context.send_activity(MessageFactory.text("An error occurred while processing your message."))


async def on_error(context: TurnContext, error: Exception):
    error_message = "Error:\n [on_turn_error] Not handled Properly: " f"{error}"
    print(error_message, file=sys.stderr)
    traceback.print_exc()

    bug_msg = "The bot encountered an error or bug"
    await context.send_activity(bug_msg)
    fix_msg = "To continue to run this bot smoothly, please fix " "bot source code"
    await context.send_activity(fix_msg)

    if context.activity.channel_id == "emulator":
        trace_activity = Activity(
            label="TurnError",
            name="on_turn_error Trace",
            timestamp=datetime.utcnow(),
            type=ActivityTypes.trace,
            value=f"{error}",
            value_type="https://botframework.com/schemas/error",
        )
        await context.send_activity(trace_activity)


class TeamsUserManager:
    def __init__(self, app_id: str, app_password: str, tenant_id: str):
        self.app_id = app_id
        self.app_password = app_password
        self.tenant_id = tenant_id
        self.graph_url = "https://graph.microsoft.com/v1.0"

    async def check_user_exists(self, email):
        try:
            exists = await sync_to_async(User.objects.filter(email=email).exists)()
        except Exception as e:
            exists = False
            print("error", e)
        return exists

    async def get_app_access_token(self):
        token_url = "https://login.microsoftonline.com/" f"{self.tenant_id}/oauth2/v2.0/token"

        data = {
            'grant_type': 'client_credentials',
            'client_id': self.app_id,
            'client_secret': self.app_password,
            'scope': ' '.join(['https://graph.microsoft.com/.default']),
        }

        try:
            response = requests.post(token_url, data=data)

            if response.status_code == 200:
                token_data = response.json()
                token = f"Bearer {token_data['access_token']}"
                print("Successfully obtained token")
                return token

            print(f"Token request failed: {response.text}")
            return None

        except Exception as e:
            print(f"Token request error: {str(e)}")
            return None

    async def get_user_details(self, user_id):
        print(f"\n=== Getting user details for ID: {user_id} ===")

        access_token = await self.get_app_access_token()
        if not access_token:
            print("Failed to get access token")
            return None

        headers = {
            'Authorization': access_token,
            'Content-Type': 'application/json',
        }

        try:
            url = f"{self.graph_url}/users/{user_id}"
            print(f"Making Graph API request to: {url}")
            response = requests.get(url, headers=headers)

            if response.status_code == 200:
                user_data = response.json()
                result = {
                    'email': user_data.get('mail'),
                    'name': user_data.get('displayName'),
                    'id': user_data.get('id'),
                }
                return result

            print(f"Failed to get user details. Response: {response.text}")

            return None

        except Exception as e:
            print(f"Exception during Graph API request: {str(e)}")
            return None

    async def extract_user_info(self, activity):
        user_info = {
            'email': None,
            'name': None,
            'id': None,
            'user_exists': False,
        }
        try:
            channel_id = getattr(activity, 'channel_id', '').lower()
            if channel_id == 'msteams':
                if hasattr(activity, 'from_property'):
                    user_info['name'] = getattr(
                        activity.from_property,
                        'name',
                        None,
                    )
                    user_info['id'] = getattr(
                        activity.from_property,
                        'aad_object_id',
                        None,
                    )
                if user_info['id']:
                    graph_user_info = await self.get_user_details(user_info['id'])
                    if graph_user_info:
                        user_info.update(graph_user_info)
                        if user_info['email']:
                            user_info['user_exists'] = await self.check_user_exists(user_info['email'])
                        print("Updated user info with Graph API data: " f"{json.dumps(user_info, indent=2)}")

            print(f"\nExtracted user info: {json.dumps(user_info, indent=2)}")
            return user_info

        except Exception as e:
            print(f"Exception during user info extraction: {str(e)}")
            return user_info


async def get_teams_manager_and_adapter(bot_id):
    """
    Initializes the Teams Manager and Adapter.

    :param application_id: Extracted application ID from the request body.
    :return: A tuple containing (TeamsUserManager, BotFrameworkAdapter)
    """
    azure_config = await sync_to_async(lambda: ChatBotConfiguration.objects.select_related('project').get(id=bot_id))()
    project_id = azure_config.project.id
    app_id = azure_config.application_id
    app_password = decrypt_data(azure_config.application_secret)
    tenant_id = azure_config.tenant_id
    teams_manager = TeamsUserManager(
        app_id=app_id,
        app_password=app_password,
        tenant_id=tenant_id,
    )
    settings = BotFrameworkAdapterSettings(
        teams_manager.app_id,
        teams_manager.app_password,
    )
    os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'True'
    adapter = BotFrameworkAdapter(settings)
    return teams_manager, adapter, project_id


@csrf_exempt
def messages(request, bot_id):
    if request.method == "POST":
        try:
            raw_body = request.body.decode('utf-8')

            # Expecting Teams-style JSON payloads only
            body = json.loads(raw_body)
            teams_manager, adapter, project_id = async_to_sync(get_teams_manager_and_adapter)(bot_id)
            auth_header = request.headers.get("Authorization", '')

            activity = Activity().deserialize(body)
            user_info = async_to_sync(teams_manager.extract_user_info)(activity)
            activity.channel_data = activity.channel_data or {}
            activity.channel_data.update(
                {
                    'user_email': user_info['email'],
                    'user_name': user_info['name'],
                    'user_id': user_info['id'],
                    'project_id': project_id,
                    'bot_id': bot_id,
                }
            )
            BOT = EchoBot()
            response = async_to_sync(adapter.process_activity)(
                activity,
                auth_header,
                BOT.on_turn,
            )  # noqa: F841
            print("Query processed successfully!!!", response)

            return HttpResponse(status=200)

        except Exception as e:
            print(f"\n!!! Error processing message: {str(e)}")
            import traceback

            print(f"Traceback: {traceback.format_exc()}")
            return JsonResponse({"error": str(e)}, status=500)

    return HttpResponse(status=405)
