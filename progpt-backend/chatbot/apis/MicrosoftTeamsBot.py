import os
import sys
import html
import json
import requests
import traceback
from datetime import datetime
from django.conf import settings
from projects.models import Project
from asgiref.sync import sync_to_async
from django.contrib.auth.models import User
from botbuilder.core import (
    ActivityHandler,
    BotFrameworkAdapter,
    BotFrameworkAdapterSettings,
    MessageFactory,
    TurnContext,
)
from projects.models import ProjectMember
from urllib.parse import parse_qs, unquote
from accounts.models import OrganizationMember
from chatbot.models import TeamsConversationState
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from botbuilder.schema import Activity, ActivityTypes, ChannelAccount


class EchoBot(ActivityHandler):
    def __init__(self):
        self.conversation_id = ""
        super().__init__()

    async def on_members_added_activity(
        self, members_added: [ChannelAccount], turn_context: TurnContext  # type: ignore
    ):
        for member in members_added:
            if member.id != turn_context.activity.recipient.id:
                await turn_context.send_activity("Hello and welcome to ProGPT")

    @sync_to_async
    def get_user_sync(self, email):
        try:
            user = User.objects.get(email=email)
            return user
        except User.DoesNotExist:
            print(f"No user found with email: {email}")
            return None
        except Exception as e:
            print(f"Error fetching user project(s): {e}")
            return None

    @sync_to_async
    def switch_project(self, user, project_input):
        try:
            '''Split the input into organization name and project name'''
            if ':' not in project_input:
                return False, "Invalid format. Please use the format: Use_Project<Org_name:Project>"

            org_name, project_name = project_input.split(':', 1)
            org_name = org_name.strip()
            project_name = project_name.strip()

            if (
                not org_name
                or not project_name
                or (org_name == "Org_name" and project_name == "Project")
            ):
                return False, "Both organization name and project name are required."

            '''Check if it's user's personal organization'''
            if org_name.lower() in ['my organization', 'my_organization', 'myorganization']:
                project = Project.objects.filter(user=user, name=project_name).first()
                if project:
                    TeamsConversationState.objects.update_or_create(
                        user_email=user.email,
                        defaults={'project_id': str(project.id), 'project_name': project.name},
                    )
                    return True, f"Switched to your personal project: {project.name}"
                return False, f"No personal project found with name: {project_name}"

            '''Check for organization projects'''
            organization_member = OrganizationMember.objects.filter(
                user=user.profile, organization__name=org_name, invitation_accepted=True
            ).first()

            if not organization_member:
                return False, f"You are not a member of the organization: {org_name}"

            '''Find the project in the specified organization'''
            project = Project.objects.filter(
                organization_id=organization_member.organization.id, name=project_name
            ).first()

            if not project:
                return False, f"Project '{project_name}' not found in organization '{org_name}'"

            '''Verify user has proper access rights'''
            has_access = ProjectMember.objects.filter(
                user=user.profile,
                project=project,
                role__in=[
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.ORG_OWNER,
                    ProjectMember.PROJECT_ADMIN,
                    ProjectMember.PROJECT_USER,
                ],
                invitation_accepted=True,
            ).exists()

            if not has_access:
                return (
                    False,
                    f"You don't have access to project '{project_name}' in organization '{org_name}'",
                )

            '''Switch to the project'''
            TeamsConversationState.objects.update_or_create(
                user_email=user.email,
                defaults={'project_id': str(project.id), 'project_name': project.name},
            )
            print(f"Switched to - ID: {project.id}, Name: {project.name}, Organization: {org_name}")
            return True, f"Switched to project: {project.name} in organization: {org_name}"

        except Exception as e:
            print(f"Error switching project: {e}")
            return False, "An error occurred while switching projects. Please try again later."

    @sync_to_async
    def list_projects(self, user):
        try:
            organization_members = OrganizationMember.objects.filter(
                user=user.profile, invitation_accepted=True
            )

            org_specific_projects = {}
            for member in organization_members:
                org_projects = (
                    Project.objects.filter(organization_id=member.organization.id)
                    .exclude(user=user)
                    .values_list('name', 'id')
                )

                accessible_projects = []
                for project in org_projects:
                    project_id = project[1]
                    is_user_authorised = ProjectMember.objects.filter(
                        user=user.profile,
                        project_id=project_id,
                        role__in=[
                            ProjectMember.ORG_ADMIN,
                            ProjectMember.ORG_OWNER,
                            ProjectMember.PROJECT_ADMIN,
                            ProjectMember.PROJECT_USER,
                        ],
                        invitation_accepted=True,
                    ).exists()
                    if is_user_authorised:
                        accessible_projects.append(project[0])

                if accessible_projects:
                    org_specific_projects[member.organization.name] = accessible_projects

            print(f"Organization-specific Projects: {org_specific_projects}")
            # Fetch projects that belong to the user
            user_projects = Project.objects.filter(user=user).values_list('name', flat=True)

            response_data = {
                'user_projects': list(user_projects),
                'org_projects': org_specific_projects,
            }
            return response_data
        except Exception as e:
            print(f"Error listing projects: {e}")
            return "Error retrieving projects list."

    async def on_message_activity(self, turn_context: TurnContext):
        message = html.unescape(unquote(str(turn_context.activity.text).strip()))
        email = turn_context.activity.channel_data.get('user_email')

        if not email:
            return await turn_context.send_activity(
                MessageFactory.text("Sorry, I couldn't find your email address in my database.")
            )

        user = await self.get_user_sync(email)
        if not user:
            return await turn_context.send_activity(
                MessageFactory.text(
                    "Sorry, I couldn't find any associated project from your Email. "
                    "Please create a new project on ProGPT (https://progpt.biz) and try again."
                )
            )

        if (
            message.startswith("Use_Project<")
            and (message.endswith(">"))
            or message.startswith("/use_project<")
            and (message.endswith(">"))
        ):
            if message == "/use_project<org_name:project>":
                return await turn_context.send_activity(
                    MessageFactory.text(
                        "Please specify the project name in the format Use_Project<Org_name:Project>"
                    )
                )
            project_input = message[12:-1]
            print(f"Attempting to switch to project: {project_input}")
            success, response = await self.switch_project(user, project_input)
            if success:
                return await turn_context.send_activity(MessageFactory.text(response))
            else:
                return await turn_context.send_activity(MessageFactory.text(response))

        elif message == "My_Projects" or message == "/my_projects":
            projects_list = await self.list_projects(user)
            if isinstance(projects_list, str) and 'error' in projects_list:
                return await turn_context.send_activity(MessageFactory.text(projects_list['error']))

            user_projects = projects_list['user_projects']
            org_projects = projects_list['org_projects']

            response_message = "**My Organization :**\n"

            if user_projects:
                response_message += "\n".join(f"\n• {project}" for project in user_projects) + "\n"
            else:
                response_message += "\n• None\n"

            if org_projects:
                for org_name, projects in org_projects.items():
                    if projects:
                        response_message += f"\n **{org_name} :**\n"
                        response_message += (
                            "\n".join(f"\n  • {project}" for project in projects) + "\n"
                        )
                    else:
                        response_message += f"\n **{org_name} :**\n"
                        response_message += "\n  • None\n"
            # else:
            #     response_message += "\n• None\n"
            return await turn_context.send_activity(MessageFactory.text(response_message))

        try:
            current_state = await sync_to_async(
                lambda: TeamsConversationState.objects.filter(user_email=email).first()
            )()

            if not current_state:
                current_state = await get_or_create_state(email, user)

            project_exists = await sync_to_async(
                Project.objects.filter(id=current_state.project_id).exists
            )()

            if not project_exists:
                return await turn_context.send_activity(
                    MessageFactory.text(
                        "The configured project no longer exists. Please contact support."
                    )
                )
        except Exception as e:
            print(f"Error checking project existence: {e}")
            return await turn_context.send_activity(
                MessageFactory.text(
                    "Error verifying project configuration."
                    "Kindly Create a new project on ProGPT (https://progpt.biz) and try again."
                )
            )

        if not current_state.project_id:
            return await turn_context.send_activity(
                MessageFactory.text("No project is configured for the BOT.")
            )
        try:
            api_prefix = 'api'  # Default prefix
            if settings.ENVIRONMENT == 'staging':
                api_prefix = 'api-stage'
            elif settings.ENVIRONMENT == 'testing':
                api_prefix = 'api-test'
            url = f'https://{api_prefix}.progpt.biz/chat/response/'
            print(f"URL: {url}", "\n", settings.ENVIRONMENT, "\n", api_prefix)

        except Exception as e:
            print(f"Error determining API prefix: {e}")
            return await turn_context.send_activity(
                MessageFactory.text("Error determining API prefix.")
            )
        try:
            response = requests.post(
                url,
                json={
                    'conversation_id': self.conversation_id,
                    "id": str(current_state.project_id),
                    'user_message': message,
                },
                headers={
                    'Content-Type': 'application/json',
                },
            )
            if response.status_code == 200:
                api_response = response.json()
                try:
                    if (
                        api_response['message'] == "Your plan has expired"
                        and api_response['status'] == '403'
                    ):
                        return await turn_context.send_activity(
                            MessageFactory.text(
                                "Sorry, Your plan has expired, Kindly renew your plan or contact support for further assistance"
                            )
                        )
                except Exception as e:
                    print("error:", e)
                    print("KeyError in api_response['message']:", response)

                self.conversation_id = api_response['conversation_id']
                bot_message = api_response['bot_message']['bot_message']
                current_state = await get_or_create_state(email, user)
                if current_state:
                    project_name = (
                        current_state.project_name if current_state else "Unknown Project"
                    )
                    formatted_message = f"{project_name}: {bot_message}"
                else:
                    return await turn_context.send_activity(
                        MessageFactory.text("No projects found. Please create a project first.")
                    )
                return await turn_context.send_activity(MessageFactory.text(formatted_message))
            else:
                print('Error Response:', response.status_code)
                return await turn_context.send_activity(
                    MessageFactory.text("Sorry, I couldn't process your message.")
                )
        except Exception as e:
            print(f"Error in on_message_activity: {e}")
            traceback.print_exc(file=sys.stdout)
            return await turn_context.send_activity(
                MessageFactory.text("An error occurred while processing your message.")
            )


@sync_to_async
def get_or_create_state(email, user):
    state = TeamsConversationState.objects.filter(user_email=email).first()
    if not state:
        user_project = Project.objects.filter(user=user).order_by('created_at').first()
        if user_project:
            state = TeamsConversationState.objects.create(
                user_email=email, project_id=user_project.id, project_name=user_project.name
            )
    return state


async def on_error(context: TurnContext, error: Exception):
    print(f"Error: \n [on_turn_error] Not handled Properly: {error}", file=sys.stderr)
    traceback.print_exc()

    await context.send_activity("The bot encountered an error or bug")
    await context.send_activity("To continue to run this bot smoothly, please fix bot source code")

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
    def __init__(self, app_id, app_password, tenant_id):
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
        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"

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

        headers = {'Authorization': access_token, 'Content-Type': 'application/json'}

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
        user_info = {'email': None, 'name': None, 'id': None, 'user_exists': False}
        try:
            channel_id = getattr(activity, 'channel_id', '').lower()
            if channel_id == 'msteams':
                if hasattr(activity, 'from_property'):
                    user_info['name'] = getattr(activity.from_property, 'name', None)
                    user_info['id'] = getattr(activity.from_property, 'aad_object_id', None)
                if user_info['id']:
                    graph_user_info = await self.get_user_details(user_info['id'])
                    if graph_user_info:
                        user_info.update(graph_user_info)
                        if user_info['email']:
                            user_info['user_exists'] = await self.check_user_exists(
                                user_info['email']
                            )
                        print(
                            f"Updated user info with Graph API data: {json.dumps(user_info, indent=2)}"
                        )
            elif channel_id == 'slack':
                if hasattr(activity, 'channel_data') and activity.channel_data.get('SlackMessage'):
                    slack_data = activity.channel_data['SlackMessage']
                    slack_event = slack_data.get('event', {})
                    user_id = slack_event.get('user')
                    team_id = slack_data.get('team_id')

                    if hasattr(activity, 'from_property'):
                        user_info['name'] = getattr(activity.from_property, 'name', None)
                        user_info['id'] = f"{user_id}:{team_id}" if user_id and team_id else None

                    # Construct email from Slack username (temporary solution)
                    if user_info['name']:
                        user_info['email'] = f"{user_info['name']}@habilelabs.io"
                        if user_info['email']:
                            user_info['user_exists'] = await self.check_user_exists(
                                user_info['email']
                            )

            print(f"\nExtracted user info: {json.dumps(user_info, indent=2)}")
            return user_info

        except Exception as e:
            print(f"Exception during user info extraction: {str(e)}")
            return user_info


BOT = EchoBot()
MS_TEAMS_APP_ID = settings.MS_TEAMS_APP_ID
MS_TEAMS_TENANT_ID = settings.MS_TEAMS_TENANT_ID
MS_TEAMS_APP_PASSWORD = settings.MS_TEAMS_APP_PASSWORD
MS_TEAMS_MANAGER = TeamsUserManager(
    app_id=MS_TEAMS_APP_ID, app_password=MS_TEAMS_APP_PASSWORD, tenant_id=MS_TEAMS_TENANT_ID
)
SETTINGS = BotFrameworkAdapterSettings(app_id=MS_TEAMS_APP_ID, app_password=MS_TEAMS_APP_PASSWORD)
ADAPTER = BotFrameworkAdapter(settings=SETTINGS)


@csrf_exempt
async def Messages(request):
    if request.method == "POST":
        try:
            raw_body = request.body.decode('utf-8')

            if raw_body.startswith('token='):
                params = parse_qs(raw_body)
                slack_data = {
                    'team_id': params.get('team_id', [None])[0],
                    'user_id': params.get('user_id', [None])[0],
                    'user_name': params.get('user_name', [None])[0],
                    'command': params.get('command', [None])[0],
                    'text': params.get('text', [''])[0],
                }

                if slack_data['command'] == '/my_projects':
                    return JsonResponse(
                        {
                            "response_type": "in_channel",
                            "text": f"👋 Hello {slack_data['user_name']}! Fetching your projects...",
                        }
                    )
                elif slack_data['command'] == '/use_project<org_name:project>':
                    return JsonResponse(
                        {
                            "response_type": "in_channel",
                            "text": f"👋 Hello {slack_data['user_name']}! Switching to project...follow the instructions...",
                        }
                    )
                return HttpResponse(status=200)
            else:
                body = json.loads(raw_body)
                auth_header = request.headers.get("Authorization", '')

            activity = Activity().deserialize(body)
            print("\nExtracting user information...")
            user_info = await MS_TEAMS_MANAGER.extract_user_info(activity)

            if not user_info['user_exists']:
                await ADAPTER.process_activity(
                    activity,
                    auth_header,
                    lambda turn_context: turn_context.send_activity(
                        MessageFactory.text(
                            "I couldn't find your email in our database. "
                            "Please register your MS Teams email on ProGPT (https://progpt.biz) "
                            "and create a project to start using this bot."
                        )
                    ),
                )
                return HttpResponse(status=200)

            activity.channel_data = activity.channel_data or {}
            activity.channel_data.update(
                {
                    'user_email': user_info['email'],
                    'user_name': user_info['name'],
                    'user_id': user_info['id'],
                }
            )
            response = await ADAPTER.process_activity(
                activity, auth_header, BOT.on_turn
            )  # noqa: F841
            print("Query processed successfully!!!", response)

            return HttpResponse(status=200)

        except Exception as e:
            print(f"\n!!! Error processing message: {str(e)}")
            import traceback

            print(f"Traceback: {traceback.format_exc()}")
            return JsonResponse({"error": str(e)}, status=500)

    return HttpResponse(status=405)
