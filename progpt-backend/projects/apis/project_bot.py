import msal
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from projects.serializers import ChatBotConfigurationSerializer, SendUrlLinkSerializer, ApiKeySerializer
from projects.models import Project, SlackIntegration, ChatBotConfiguration, ProjectMember, ApiKey
from progpt_backend.utils import encrypt_data
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from django.contrib.auth.models import User
from progpt_backend.emails import SendUrlLink, DomainException
import requests
from django.shortcuts import redirect
from django.http import HttpResponse
from django.conf import settings
from django.http import JsonResponse
from slack_bolt import App
from slack_bolt.adapter.django import SlackRequestHandler
from django.views.decorators.csrf import csrf_exempt
from slack_bolt.authorization.authorize import AuthorizeResult
from projects.swagger import get_project_teams_bot_view_schema, post_project_teams_bot_view_schema, put_project_teams_bot_view_schema, delete_project_teams_bot_view_schema, post_send_url_email_schema, get_api_key_exists_schema, post_create_api_key_schema, delete_api_key_schema
import json
from projects.bot_utils import generate_uuid_from_string, handle_chat_response
from accounts.models import Organization
from chatbot.models import ChatConversation
from channels.db import database_sync_to_async
from progpt_backend.custom_permissions import IsMainPlatformUser
SLACK_CLIENT_ID = settings.SLACK_CLIENT_ID
SLACK_CLIENT_SECRET = settings.SLACK_CLIENT_SECRET
SLACK_REDIRECT_URI = settings.SLACK_REDIRECT_URI
SLACK_SIGNING_SECRET = settings.SLACK_SIGNING_SECRET


# MSAL (Microsoft Authentication Library)
class TeamsConnectionAPIView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_project_teams_bot_view_schema
    def get(self, request, project_id):
        type = request.query_params.get('type')
        data = ChatBotConfiguration.objects.filter(project_id=project_id, type=type).first()
        serlialized_data = ChatBotConfigurationSerializer(data)
        return Response({'url': serlialized_data.data}, status=status.HTTP_200_OK)

    @post_project_teams_bot_view_schema
    def post(self, request, project_id):
        serializer = ChatBotConfigurationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        app_id = serializer.validated_data["application_id"]
        app_password = serializer.validated_data["application_secret"]
        tenant_id = serializer.validated_data["tenant_id"]
        type = serializer.validated_data["type"]
        project = Project.objects.get(id=project_id)
        is_application_exists = ChatBotConfiguration.objects.filter(application_id=app_id, type=type).exists()
        if is_application_exists:
            return Response({"error": "Application already exists"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            app = msal.ConfidentialClientApplication(app_id, authority=f"https://login.microsoftonline.com/{tenant_id}", client_credential=app_password)
            result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])

            if "access_token" in result:
                serializer.validated_data["application_secret"] = encrypt_data(app_password)
                serializer.save(project=project)
                return Response(
                    {"url": serializer.data, "message": "Authentication successful"},
                    status=status.HTTP_200_OK,
                )

            return Response({"error": result.get("error_description", "Unknown error")}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @put_project_teams_bot_view_schema
    def put(self, request, project_id):
        """
        Update Microsoft Teams Bot configuration
        """
        type = request.query_params.get('type')
        given_data = ChatBotConfiguration.objects.get(project_id=project_id, type=type)
        serializer = ChatBotConfigurationSerializer(given_data, data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        app_id = serializer.validated_data["application_id"]
        app_password = serializer.validated_data["application_secret"]
        tenant_id = serializer.validated_data["tenant_id"]

        try:
            app = msal.ConfidentialClientApplication(app_id, authority=f"https://login.microsoftonline.com/{tenant_id}", client_credential=app_password)
            result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])

            if "access_token" in result:
                serializer.validated_data["application_secret"] = encrypt_data(app_password)
                serializer.save()
                return Response(
                    {"url": serializer.data, "message": "Update successfully"},
                    status=status.HTTP_200_OK,
                )

            return Response({"error": result.get("error_description", "Unknown error")}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @delete_project_teams_bot_view_schema
    def delete(self, request, project_id):
        try:
            type = request.query_params.get('type')
            data = ChatBotConfiguration.objects.get(project_id=project_id, type=type)
            data.delete()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class CreateApiKeyView(APIView):
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    # authentication_classes = [MainPlatformJWTAuthentication]

    @get_api_key_exists_schema
    def get(self, request, org_id, project_id):

        is_api_key_exists = SlackIntegration.objects.filter(organization_id=org_id, agent_id=project_id).exists()

        return Response({"is_api_key_exists": is_api_key_exists}, status=status.HTTP_200_OK)

    @post_create_api_key_schema
    def post(self, request, org_id, project_id):

        # project_id = kwargs.get('project_id')
        project = Project.objects.get(id=project_id)
        organization = Organization.objects.get(id=org_id)
        serializer = ApiKeySerializer(data=request.data, context={'project': project, 'organization': organization})

        if not serializer.is_valid():
            return Response(serializer.errors)

        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @delete_api_key_schema
    def delete(self, request, org_id, project_id):
        api_key = ApiKey.objects.filter(organization_id=org_id, project_id=project_id, api_type=ApiKey.SLACK).first()
        slack_details = SlackIntegration.objects.filter(organization_id=org_id, agent_id=project_id).first()
        if not api_key:
            return Response({"message": "API key not found"}, status=status.HTTP_404_NOT_FOUND)
        api_key.delete()
        if slack_details:
            active_agent = slack_details.active_agent_id
            if active_agent == project_id:
                SlackIntegration.objects.filter(workspace_id=slack_details.workspace_id).update(active_agent_id=None)
            slack_details.delete()
        return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)


class SendUrlLinkView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_send_url_email_schema
    def post(self, request, project_id):
        try:
            type = request.query_params.get('type')
            serializer = SendUrlLinkSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            to_email = serializer.validated_data.get('email')
            bot_url = ChatBotConfiguration.objects.get(project_id=project_id, type=type).url
            project_name = Project.objects.get(id=project_id).name
            try:
                to_user_name = User.objects.get(email=to_email)
                to_user_name = to_user_name.get_full_name()
            except Exception:
                to_user_name = 'User'

            sender_name = request.user.get_full_name() or 'Project Manager'
            SendUrlLink(to_email=to_email, bot_url_link=bot_url, to_user_name=to_user_name, sender_name=sender_name, project_name=project_name)
            return Response({'message': 'Email sent successfully'}, status=status.HTTP_200_OK)
        except DomainException as e:
            return Response(
                {'error': 'Invalid email', 'type': 'DomainException', 'error-detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class SlackOAuthView(APIView):
    """
    Step 1: Redirect user to Slack OAuth authorization
    """

    def get(self, request):
        slack_auth_url = (
            f"https://slack.com/oauth/v2/authorize?"
            f"client_id={SLACK_CLIENT_ID}"
            f"&scope=app_mentions:read,canvases:read,channels:read,chat:write,"
            f"chat:write.public,chat:write.customize,im:write,im:read,im:history,"
            f"groups:read,users:read.email,users:read,channels:join,mpim:read,"
            f"channels:history,groups:history,mpim:history,commands"
            f"&redirect_uri={SLACK_REDIRECT_URI}"
        )

        return redirect(slack_auth_url)


class SlackOAuthCallbackView(APIView):
    """
    Step 2: Handle Slack OAuth callback and store tokens
    """

    def get(self, request):
        code = request.GET.get("code")
        if not code:
            return HttpResponse("<h1>Thank you!</h1>", status=400)

        # Exchange code for access token
        token_url = "https://slack.com/api/oauth.v2.access"
        data = {
            "client_id": SLACK_CLIENT_ID,
            "client_secret": SLACK_CLIENT_SECRET,
            "code": code,
            "redirect_uri": SLACK_REDIRECT_URI,
        }
        response = requests.post(token_url, data=data).json()

        if not response.get("ok"):
            return HttpResponse(f"<h1>Thank you!</h1><p>Error: {response.get('error')}</p>", status=400)

        # Save Slack credentials in database
        workspace_id = response["team"]["id"]
        slack_access_token = response["access_token"]
        bot_user_id = response["bot_user_id"]
        team_name = response["team"]["name"]
        # Get all integrations for the same workspace
        existing_integrations = SlackIntegration.objects.filter(workspace_id=workspace_id)

        # Check if the decrypted access token already exists
        duplicate_exists = False
        for integration in existing_integrations:
            try:
                if integration.slack_token == slack_access_token:
                    duplicate_exists = True
                    break
            except Exception as e:
                # Catch decryption errors if any
                print(f"Decryption failed: {e}")

        if not duplicate_exists:
            # Optional: remove older entries before saving new one
            existing_integrations.delete()

            # Save the new one
            integration = SlackIntegration(workspace_id=workspace_id, bot_user_id=bot_user_id, team_name=team_name)
            integration.slack_token = slack_access_token  # setter encrypts
            integration.save()

        html_content = """
        <html>
        <head><title>Thank You!</title></head>
        <body>
            <h1>Thank you!</h1>
            <p>Redirecting to the Slack App... <a href="slack://app">click here</a>.</p>
            <p>If you use the browser version of Slack, click <a target="_blank" href="https://slack.com">this link</a> instead.</p>
            <script>
                setTimeout(function() {
                    window.location.href = "slack://open";
                }, 2000);
            </script>
        </body>
        </html>
        """
        return HttpResponse(html_content)


def authorize_function(context):
    team_id = context.get("team_id")

    if not team_id:
        return None  # Returning None if team_id is missing

    try:
        slack_integration = SlackIntegration.objects.filter(workspace_id=team_id).first()
        return AuthorizeResult(bot_token=slack_integration.slack_token, team_id=team_id, enterprise_id=None)  # Change this if you support enterprise Slack workspaces
    except SlackIntegration.DoesNotExist:
        return None
    except Exception:
        return None


app = App(signing_secret=SLACK_SIGNING_SECRET, authorize=lambda context: authorize_function(context))


# Slack Request Handler
handler = SlackRequestHandler(app)


@app.command("/switch_agent")
def switch_agent(ack, body, respond):
    """Handles `/switch_agent` command for switching projects in an organization."""
    ack()  # Acknowledge the command

    workspace_id = body.get("team_id")
    text = body.get("text").strip().split(maxsplit=1)  # Get user input as a list

    if len(text) < 2:
        respond("❗ Usage: `/switch_agent <organization_name> <agent_name>`")
        return

    organization_name, agent_name = text[0], text[1]

    organization_name = organization_name + " Organization"

    # Get organization name
    try:
        organization = Organization.objects.get(name=organization_name)
    except Organization.DoesNotExist:
        respond(f"🚫 Organization name `{organization_name}` not found.")
        return

    # Get project under the organization
    try:
        project = Project.objects.get(name=agent_name, organization=organization)
    except Project.DoesNotExist:
        respond(f"🚫 No project with name `{agent_name}` found under `{organization_name}`.")
        return

    is_agent_active = SlackIntegration.objects.filter(workspace_id=workspace_id, agent_id=project.id, organization_id=organization.id).exists()

    if not is_agent_active:
        respond("⚠️ You are not connected to this Agent in Slack. Please connect first.")
        return
    # Update the active project for this workspace
    SlackIntegration.objects.filter(workspace_id=workspace_id).update(active_agent_id=project.id)

    # Success response
    respond(f"✅ Now working on `{project.name}` Agent under `{organization.name}`.")


@app.command("/list_agents")
def list_agents(ack, body, respond):
    """Handles the `/list_agents` Slack command to list projects under the user's workspace."""
    ack()  # Acknowledge the request

    # Extract workspace ID from request
    workspace_id = body.get("team_id")

    # Fetch all Slack integrations for this workspace
    slack_integrations = SlackIntegration.objects.filter(workspace_id=workspace_id)

    if not slack_integrations.exists():
        respond("❗ No integrations found for this workspace.")
        return

    # Dictionary to group projects under their organizations
    organization_projects = {}

    for integration in slack_integrations:
        if not integration.agent_id or not integration.organization_id:
            continue

        organization = Organization.objects.filter(id=integration.organization_id).first()
        project = Project.objects.filter(id=integration.agent_id).first()

        if not organization or not project:
            continue

        org_name = organization.name
        proj_name = project.name
        active_agent_id = integration.active_agent_id  # Get active agent

        # Highlight the active project in **bold**
        if str(integration.agent_id) == str(active_agent_id):
            proj_name = f"`{proj_name}`"

        if org_name not in organization_projects:
            organization_projects[org_name] = []

        organization_projects[org_name].append(proj_name)

    # Construct the response message
    if not organization_projects:
        respond("🚫 No Agents found under this workspace.")
        return

    response_text = "*Agents under this workspace:*\n"

    for org_name, projects in organization_projects.items():
        project_list = "\n".join(f"• {project}" for project in projects)
        response_text += f"\n*Organization `{org_name}`:*\n{project_list}\n"

    respond(response_text)


# Active tab tracking
active_tab = {}
user_api_keys = {}


def update_home_tab(client, user_id, active_button="home"):
    """Dynamically updates the Slack Home Tab UI based on the selected tab."""

    active_tab[user_id] = active_button

    buttons = ["home", "Connection"]
    elements = [
        {
            "type": "button",
            "text": {"type": "plain_text", "text": btn.replace("_", " ").title()},
            **({"style": "primary"} if btn == active_button else {}),
            "action_id": f"{btn.lower()}_clicked",
        }
        for btn in buttons
    ]

    # Home tab content
    if active_button == "home":
        content_blocks = [
            {"type": "section", "text": {"type": "mrkdwn", "text": "*Welcome to the Home Tab!*"}},
            {"type": "section", "text": {"type": "mrkdwn", "text": "Here you can access your main dashboard."}},
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": "*Use the tabs above to navigate.*"}},
        ]

    # Connection tab content
    elif active_button == "Connection":
        content_blocks = [
            {"type": "section", "text": {"type": "mrkdwn", "text": "*Connection*"}},
            {
                "type": "input",
                "block_id": "api_key_block",
                "label": {"type": "plain_text", "text": "API Key"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "api_key_input",
                    "placeholder": {"type": "plain_text", "text": "Enter your API Key here"},
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Connect"},
                        "style": "primary",
                        "action_id": "connect_clicked",
                    }
                ],
            },
            {"type": "divider"},
        ]

        # Dynamically add success or error messages based on API key status
        if user_id in user_api_keys:
            if user_api_keys[user_id]:  # if project id exists (valid key)
                content_blocks.extend(
                    [
                        {"type": "section", "text": {"type": "mrkdwn", "text": "✅ ProGPT connected successfully"}},
                        {"type": "section", "text": {"type": "mrkdwn", "text": "Settings Saved Successfully"}},
                    ]
                )
            else:
                content_blocks.append(
                    {"type": "section", "text": {"type": "mrkdwn", "text": "❗ Please enter a valid API key."}},
                )

    client.views_publish(
        user_id=user_id,
        view={
            "type": "home",
            "blocks": [{"type": "actions", "elements": elements}] + content_blocks,
        },
    )


@app.event("app_home_opened")
def handle_home_open(client, event, logger):
    """Triggers when the user opens the Slack Home tab."""
    try:
        update_home_tab(client, event["user"], active_tab.get(event["user"], "home"))
    except Exception as e:
        logger.error(f"Error updating home tab: {e}")


# Handle button clicks
@app.action("home_clicked")
def handle_home_click(ack, body, client):
    ack()
    update_home_tab(client, body["user"]["id"], "home")


@app.action("connection_clicked")
def handle_connection_click(ack, body, client):
    ack()
    update_home_tab(client, body["user"]["id"], "Connection")


@app.action("connect_clicked")
def handle_connect_click(ack, body, client):
    ack()
    user_id = body["user"]["id"]
    workspace_id = body["team"]["id"]

    # Extract API key from input
    state_values = body.get("view", {}).get("state", {}).get("values", {})
    api_key = None
    for block in state_values.values():
        if "api_key_input" in block:
            api_key = block["api_key_input"]["value"]

    if api_key:
        is_api_key = False
        try:
            is_api_key = ApiKey.objects.filter(key=str(api_key))
        except Exception:
            pass
        if not is_api_key:
            user_api_keys[user_id] = None  # store empty to show error message
        else:
            project_id = ApiKey.objects.get(key=api_key).project.id
            organization_id = ApiKey.objects.get(key=api_key).organization.id
            slack_details = SlackIntegration.objects.filter(workspace_id=workspace_id).first()
            is_slack_exists = SlackIntegration.objects.filter(workspace_id=workspace_id, agent_id=project_id, organization_id=organization_id).exists()
            if not is_slack_exists:
                SlackIntegration.objects.create(
                    agent_id=project_id,
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    bot_user_id=slack_details.bot_user_id,
                    team_name=slack_details.team_name,
                    slack_access_token=slack_details.slack_access_token,
                )
            user_api_keys[user_id] = str(project_id)  # store project ID to show success
    else:
        user_api_keys[user_id] = None

    # Update connection tab with success message
    update_home_tab(client, user_id, "Connection")


@app.event("message")
def handle_slack_message(event, say, body, logger):
    """Handles incoming Slack messages and processes responses under the current project."""
    try:
        if "bot_id" in event:  # Ignore messages from bots
            return

        user_id = event.get("user")
        if not user_id:
            logger.warning("User ID not found in event.")
            return

        text = event.get("text", "").strip()
        channel = event["channel"]

        if not text:
            return

        # Get the workspace ID
        workspace_id = body.get("team_id")

        # Retrieve the active project (agent) for this user from SlackIntegration
        slack_integration = SlackIntegration.objects.filter(workspace_id=workspace_id, active_agent_id__isnull=False).first()
        if not slack_integration or not slack_integration.active_agent_id:
            say(text="⚠️ You haven't selected an Agent yet. Please select an Agent first.", channel=channel)
            return

        project_id = slack_integration.active_agent_id

        # Prepare data for chat response
        conversation_id = generate_uuid_from_string(project_id + user_id)
        data = {"user_message": text, "id": project_id, "conversation_id": conversation_id}
        chat_response = handle_chat_response(data=data, channel=ChatConversation.Channel.SLACK)

        bot_message = chat_response.get("bot_message", "I didn't understand that. Can you clarify?")

        # Send response
        say(text=bot_message, channel=channel)

    except Exception as e:
        logger.error(f"Error processing Slack message: {e}")


# Django view to handle Slack events
@csrf_exempt
def slack_events(request):
    if request.method == "POST":
        # Try to load the JSON body, but allow it to continue even if it fails

        data = request.body
        if isinstance(data, (bytes, str)):
            parsed_data = {}
        elif isinstance(data, bytes):
            parsed_data = data.decode()
            if 'payload=' in parsed_data:
                parsed_data = {}
            else:
                parsed_data = json.loads(parsed_data)

        # Challenge Verification for Slack (when Slack initially verifies the URL)
        if "challenge" in parsed_data:
            return JsonResponse({"challenge": parsed_data["challenge"]})

        # Event handling
        return handler.handle(request)
