# Standard library imports
import os
import re
import mimetypes
from datetime import datetime, timedelta
from urllib.parse import urlencode

# Django imports
from django.utils import timezone
from django.http import HttpResponse
from django.conf import settings
from django.contrib.auth.models import User

# Third-party imports
import requests
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated

# Local app imports
from projects.models import MicrosoftToken, DataSource, Project, Profile, EventLog
from progpt_backend.utils import get_response_messages
from projects.const import MAX_FILE_SIZE
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from progpt_backend.llm.const import FILE_EXTENSIONS
from progpt_backend.aws import S3
from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.utils import generate_new_file_drive_name, log_event
from projects.swagger import get_one_drive_auth_url_schema, get_one_drive_callback_schema, get_one_drive_connection_status_schema, delete_one_drive_connection_status_schema, post_one_drive_download_link_schema
from projects.utils.file_validation import FileValidator, create_error_data_instance, send_crawl_status_to_channel_layer
from urllib.parse import parse_qs
from progpt_backend.custom_permissions import IsMainPlatformUser
# from django.conf import settings
MESSAGES = get_response_messages()
s3_instance = S3()
TENANT_ID = settings.MS_GRAPH_TENANT_ID
CLIENT_ID = settings.MS_GRAPH_CLIENT_ID
REDIRECT_URI = settings.MS_GRAPH_REDIRECT_URI
CLIENT_SECRET = settings.MS_GRAPH_CLIENT_SECRET


def refresh_microsoft_token(user, user_email, project_id):
    try:
        token = MicrosoftToken.objects.get(user=user, user_email=user_email, project_id=project_id)
    except MicrosoftToken.DoesNotExist:
        return None, "No token record"

    if token.expires_at > timezone.now():
        return token.access_token, None

    # Expired — refresh it
    token_url = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "refresh_token",
        "refresh_token": token.refresh_token,
        "redirect_uri": REDIRECT_URI,
        "scope": "https://graph.microsoft.com/.default offline_access",
    }

    response = requests.post(token_url, data=data)

    if response.status_code != 200:
        return None, "Failed to refresh token"

    token_data = response.json()
    token.access_token = token_data["access_token"]
    token.refresh_token = token_data.get("refresh_token", token.refresh_token)
    token.expires_at = timezone.now() + timedelta(seconds=token_data["expires_in"])
    token.save()

    return token.access_token, None


class RedirectToOneDriveView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_one_drive_auth_url_schema
    def get(self, request):
        user = request.user
        base_url = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"

        if request.query_params.get('temp_project_id_onedrive'):
            temp_one_drive = request.query_params.get('temp_project_id_onedrive')
            params = {"client_id": CLIENT_ID, "response_type": "code", "redirect_uri": REDIRECT_URI, "response_mode": "query", "scope": "https://graph.microsoft.com/.default offline_access", "state": f"user_id={user.id}&temp_onedrive={temp_one_drive}"}
        if request.query_params.get('project_id'):
            project_id = request.query_params.get('project_id')
            params = {"client_id": CLIENT_ID, "response_type": "code", "redirect_uri": REDIRECT_URI, "response_mode": "query", "scope": "https://graph.microsoft.com/.default offline_access", "state": f"user_id={user.id}&project_id={project_id}"}
        auth_url = f"{base_url}?{urlencode(params)}"
        return Response({"auth_url": auth_url}, status=status.HTTP_200_OK)


class RedirectToOneDriveCallbackView(APIView):
    @get_one_drive_callback_schema
    def get(self, request):
        code = request.GET.get("code")
        state = request.GET.get("state")  # typically user.id passed earlier
        parsed_state = parse_qs(state)
        user_id = parsed_state.get("user_id", [None])[0]
        temp_onedrive = parsed_state.get("temp_onedrive", [None])[0]
        project_id = parsed_state.get("project_id", [None])[0]

        if not code or not state:
            return Response({"error": "Missing code or state parameter."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        token_url = "https://login.microsoftonline.com/common/oauth2/v2.0/token"

        data = {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI, "scope": "https://graph.microsoft.com/.default offline_access"}

        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        response = requests.post(token_url, data=data, headers=headers)

        if response.status_code != 200:
            return Response({"error": "Failed to exchange code.", "details": response.json()}, status=status.HTTP_400_BAD_REQUEST)

        token_data = response.json()
        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in", 0)  # seconds
        expires_at = timezone.now() + timedelta(seconds=expires_in)

        # Get user's email from Microsoft Graph
        graph_url = "https://graph.microsoft.com/v1.0/me"
        graph_headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

        graph_response = requests.get(graph_url, headers=graph_headers)

        if graph_response.status_code != 200:
            return Response({"error": "Failed to fetch user data from Microsoft Graph."}, status=status.HTTP_400_BAD_REQUEST)

        user_data = graph_response.json()
        email = user_data.get("mail") or user_data.get("userPrincipalName")
        if temp_onedrive:
            microsoft_token = MicrosoftToken.objects.filter(user=user, user_email=email, temp_project_id=temp_onedrive).exists()
        elif project_id:
            project = Project.objects.get(id=project_id)
            microsoft_token = MicrosoftToken.objects.filter(user=user, user_email=email, project_id=project_id).exists()
        else:
            microsoft_token = None
        if microsoft_token:
            return HttpResponse(
                f"""
            <html>
                <head>
                </head>
                <body>
                    <p>⚠️ The account <strong>{email}</strong> is already associated with an existing connection. Please use a different account to proceed.</p>
                    <h5>You may close this window.</h5>
                </body>
            </html>
            """,
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Save or update token in DB
        if temp_onedrive:
            MicrosoftToken.objects.update_or_create(
                user=user,
                user_email=email,
                temp_project_id=temp_onedrive,
                defaults={"access_token": access_token, "refresh_token": refresh_token, "expires_at": expires_at},
            )
        elif project_id:
            project = Project.objects.get(id=project_id)
            MicrosoftToken.objects.update_or_create(
                user=user,
                user_email=email,
                project_id=project,
                defaults={"access_token": access_token, "refresh_token": refresh_token, "expires_at": expires_at},
            )
        return HttpResponse("<html><head><script>window.close();</script></head><body><h1>Successfully connected to OneDrive. You may close this window.</h1></body></html>", status=status.HTTP_200_OK)


class OneDriveConnectedView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_one_drive_connection_status_schema
    def get(self, request):

        user = request.user
        project_id = request.query_params.get('project_id')
        temp_id = request.query_params.get('temp_project_id_onedrive')
        if project_id:
            is_onedrive_connected = MicrosoftToken.objects.filter(user=user, project_id=project_id).exists()
            lst_onedrive = MicrosoftToken.objects.filter(user=user, project_id=project_id).values_list('user_email', flat=True)
        elif temp_id:
            is_onedrive_connected = MicrosoftToken.objects.filter(user=user, temp_project_id=temp_id).exists()
            lst_onedrive = MicrosoftToken.objects.filter(user=user, temp_project_id=temp_id).values_list('user_email', flat=True)
        else:
            is_onedrive_connected = False
        if not is_onedrive_connected:
            return Response({"is_onedrive_connected": is_onedrive_connected, "email": None}, status=status.HTTP_200_OK)
        return Response({"is_onedrive_connected": is_onedrive_connected, "email": list(lst_onedrive)}, status=status.HTTP_200_OK)

    @delete_one_drive_connection_status_schema
    def delete(self, request):
        user = request.user
        email = request.query_params.get('email')
        project_id = request.query_params.get('project_id')
        temp_id = request.query_params.get('temp_project_id_onedrive')
        if temp_id:
            MicrosoftToken.objects.filter(user=user, user_email=email, temp_project_id=temp_id).delete()
        elif project_id:
            MicrosoftToken.objects.filter(user=user, user_email=email, project_id=project_id).delete()
        return Response({"message": "Successfully disconnected from OneDrive."}, status=status.HTTP_200_OK)


def check(request, file_ids, headers, results, project_instance, bill_instance, file_name_override=None):
    """
    Process OneDrive files
    Args:
        file_name_override: Optional override for the file name when keeping both versions
    """
    for file_id in file_ids:
        item_url = f"https://graph.microsoft.com/v1.0/me/drive/items/{file_id}"
        item_response = requests.get(item_url, headers=headers)

        if item_response.status_code != 200:
            results.append({"file_id": file_id, "error": "Failed to retrieve item.", "details": item_response.json()})
            continue

        item_data = item_response.json()
        file_name = file_name_override or item_data.get("name")  # Use override if provided
        download_url = item_data.get("@microsoft.graph.downloadUrl")
        file_size = item_data.get("size")

        # Validate file extension
        if file_name and not file_name.lower().endswith(FILE_EXTENSIONS):
            results.append({"file_id": file_id, "name": file_name, "error": "Unsupported file type."})
            continue

        # Check file size before download
        if file_size and file_size > MAX_FILE_SIZE:
            results.append({"file_id": file_id, "name": file_name, "error": MESSAGES['create-project.file-size-error']})
            continue

        try:
            download_response = requests.get(download_url)
            download_response.raise_for_status()
        except Exception as e:
            results.append({"file_id": file_id, "name": file_name, "error": f"Download failed: {str(e)}"})
            continue

        # Use the provided file name or generate one
        relative_path = os.path.join(str(project_instance.id), file_name)
        full_path = os.path.join(settings.MEDIA_ROOT, relative_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)

        with open(full_path, "wb") as f:
            f.write(download_response.content)

        validation_result = FileValidator.validate_file(full_path, file_name)

        if validation_result['is_corrupt']:
            error_message = "Unable to process the file"
            data_instance = create_error_data_instance(file_name, project_instance, request.user, error_message, "one_drive")
            data_instance.save()
            send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
            continue

        if validation_result['is_password_protected']:
            error_message = "Unable to read protected file"
            data_instance = create_error_data_instance(file_name, project_instance, request.user, error_message, "onedrive")
            data_instance.save()
            send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
            continue

        data_instance = DataSource.objects.create(
            project=project_instance,
            name=file_name,
            data_url=full_path,
            crawled_status=DataSource.PENDING,
            type=DataSource.OneDrive,
            updated_at=datetime.now(),
            created_at=datetime.now(),
            user=request.user,
        )
        log_event(project=project_instance, event_type=EventLog.ADDED, user=request.user, message=f'File {file_name} has been added ', data_source=data_instance)
        # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
        trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
        results.append({"file_id": file_id, "name": file_name, "status": "uploaded", "s3_path": f'projects/{project_instance.id}/{file_name}'})


class GetDownloadLinkOneDriveView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_one_drive_download_link_schema
    def post(self, request, project_id):
        file_map = request.data.get("files")
        replacement_preference = request.data.get("replacementPreference", "Skip")  # Default behavior if not passed

        if not isinstance(file_map, dict):
            return Response({"error": "Request data must be a dictionary of {email: [file_ids]}."}, status=status.HTTP_400_BAD_REQUEST)

        total_files = sum(len(files) for files in file_map.values() if isinstance(files, list))
        if total_files > 10:
            return Response({"error": "Maximum of 10 files can be processed at once for OneDrive."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            project_instance = Project.objects.get(id=project_id)
            org_instance = project_instance.organization
            bill_instance = Profile.objects.get(id=org_instance.owner)
        except Project.DoesNotExist:
            return Response({"error": "Invalid project ID."}, status=status.HTTP_404_NOT_FOUND)

        plan = bill_instance.subscription
        if not plan.can_access_one_drive:
            return Response({'error': 'Your plan does not have access to One Drive features.'}, status=status.HTTP_403_FORBIDDEN)

        file_upload_loader_msg = MESSAGES['setting.files-loader']
        plan_expired = (plan.plan_name.name == 'free' and datetime.now(timezone.utc) > bill_instance.plan_expiry_at) or bill_instance.is_plan_expired
        if plan_expired:
            request.session['Expired'] = MESSAGES['plan-expired']
            file_error = request.session.pop('Expired', None)
            return Response({'error': file_error, 'project': project_id, 'file_upload_loader_msg': file_upload_loader_msg}, status=status.HTTP_400_BAD_REQUEST)

        if int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
            return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

        results = []

        for email, file_objs in file_map.items():
            if not isinstance(file_objs, list):
                results.append({"email": email, "error": "Value must be a list of file IDs."})
                continue

            access_token, error = refresh_microsoft_token(user=request.user, user_email=email, project_id=project_instance)
            if not access_token:
                results.append({"email": email, "error": f"Token fetch failed: {error}"})
                continue

            headers = {"Authorization": f"Bearer {access_token}"}

            for file_obj in file_objs:
                file_id = file_obj.get("id")
                file_name = file_obj.get("name")

                if not file_id or not file_name:
                    results.append({"email": email, "error": "Missing file id or name."})
                    continue

                try:
                    existing_files = DataSource.objects.filter(project=project_instance, type=DataSource.OneDrive, name=file_name)
                    already_existing_files = list(existing_files)

                    if already_existing_files:
                        if replacement_preference == "Keep Both":
                            file_name = generate_new_file_drive_name(file_name, project_id, media_root=settings.MEDIA_ROOT)
                        elif replacement_preference == "Replace":
                            folder_name = str(project_id)
                            for existing_file in already_existing_files:
                                local_file_path = os.path.join(settings.MEDIA_ROOT, folder_name, existing_file.name)
                                delete_embeddings(existing_file)
                                existing_file.delete()
                        else:  # Skip or unknown preference
                            results.append({"email": email, "file": file_name, "status": "Skipped (already exists)"})
                            continue

                    # Actual file download and save logic via OneDrive
                    # You should pass file_id, file_name, headers etc to the check function
                    check(request=request, file_ids=[file_id], headers=headers, results=results, project_instance=project_instance, bill_instance=bill_instance, file_name_override=file_name)  # Pass the modified file name

                except Exception as e:
                    results.append({"email": email, "file": file_name, "error": str(e)})

        return Response({"files": results}, status=status.HTTP_200_OK)
