import os
import json
import base64
import requests
import mimetypes
from datetime import datetime
import traceback

from django.conf import settings
from django.utils import timezone
from django.http import HttpResponse
from django.contrib.auth.models import User
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication

from google_auth_oauthlib.flow import Flow
from urllib.parse import urlparse, urlunparse
from projects.const import GOOGLE_API_KEY
from projects.models import GoogleDriveToken, DataSource, Project, Profile, EventLog
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from projects.const import MAX_FILE_SIZE
from progpt_backend.utils import get_response_messages, generate_new_file_drive_name, log_event
from progpt_backend.aws import S3
from projects.swagger import post_upload_google_drive_files_schema, get_google_drive_connection_status_schema, delete_google_drive_connection_status_schema, post_google_drive_connection_schema, get_google_drive_access_token_schema, get_google_drive_callback_schema
from projects.utils.file_validation import FileValidator, create_error_data_instance, send_crawl_status_to_channel_layer
from progpt_backend.custom_permissions import IsMainPlatformUser
GOOGLE_SCOPES = [
    'https://www.googleapis.com/auth/drive.readonly',
    'https://www.googleapis.com/auth/userinfo.email',
    'https://www.googleapis.com/auth/contacts',
    'openid',
]
s3_instance = S3()


def strip_http(url):
    parsed = urlparse(url)
    return parsed.netloc + parsed.path


is_local = settings.IS_PROD
if is_local:
    REDIRECT_URI = 'https://' + strip_http(os.getenv('BASE_URL', 'http://127.0.0.1:8000')) + '/projects/google/callback'
else:
    REDIRECT_URI = 'http://' + strip_http(os.getenv('BASE_URL', 'http://127.0.0.1:8000')) + '/projects/google/callback'

CLIENT_SECRET_FILE = os.path.join('projects', 'apis', 'client_secret.json')
MESSAGES = get_response_messages()


class ProjectSetting_GoogleDrive(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_google_drive_connection_schema
    def post(self, request):
        try:
            user_id = str(request.user.id)
            state_data = {'user_id': user_id}
            if request.data.get('temp_project_id'):
                state_data['temp_project_id'] = request.data.get('temp_project_id')

            if request.data.get('project_id'):
                state_data['project_id'] = request.data.get('project_id')

            state_encoded = base64.urlsafe_b64encode(json.dumps(state_data).encode()).decode()

            flow = Flow.from_client_secrets_file(CLIENT_SECRET_FILE, scopes=GOOGLE_SCOPES, redirect_uri=REDIRECT_URI)

            authorization_url, _ = flow.authorization_url(access_type='offline', include_granted_scopes='true', prompt='consent', state=state_encoded)

            return Response({'authorization_url': authorization_url, 'state': state_encoded}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


def fetch_data_with_access_token(access_token, api_endpoint):
    headers = {'Authorization': f'Bearer {access_token}'}
    response = requests.get(api_endpoint, headers=headers)
    response.raise_for_status()
    return response.json()


def refresh_access_token(refresh_token):
    """Refreshes the access token using the refresh token."""
    try:
        with open(CLIENT_SECRET_FILE) as f:
            client_data = json.load(f)

        token_url = 'https://oauth2.googleapis.com/token'
        data = {'grant_type': 'refresh_token', 'refresh_token': refresh_token, 'client_id': client_data['web']['client_id'], 'client_secret': client_data['web']['client_secret']}

        response = requests.post(token_url, data=data)

        if response.status_code == 400:
            error_data = response.json()
            if error_data.get('error') in ['invalid_grant', 'invalid_token']:
                # Delete the expired token from database
                GoogleDriveToken.objects.filter(refresh_token=refresh_token).delete()
                return None, "Refresh token has expired. Please reconnect your Google account."
            return None, f"Token refresh failed: {error_data.get('error_description', 'Unknown error')}"

        response.raise_for_status()
        token_fetch = response.json()

        # Update only the current user's token
        GoogleDriveToken.objects.filter(refresh_token=refresh_token).update(access_token=token_fetch.get('access_token', ''), expires_at=token_fetch.get('expires_in', ''))

        return token_fetch.get('access_token', ''), None

    except requests.exceptions.RequestException as e:
        return None, f"Failed to refresh token: {str(e)}"
    except Exception as e:
        return None, f"An unexpected error occurred: {str(e)}"


class ProjectSetting_GoogleDriveCallBack(APIView):
    @get_google_drive_callback_schema
    def get(self, request):
        try:
            code = request.GET.get('code')
            state_encoded = request.GET.get('state')
            state_data = json.loads(base64.urlsafe_b64decode(state_encoded.encode()).decode())
            user_ID = state_data.get('user_id')
            user = User.objects.get(id=user_ID)

            if not code or not state_encoded:
                return HttpResponse("❌ Missing 'code' or 'state' in the URL.", status=400)

            flow = Flow.from_client_secrets_file(CLIENT_SECRET_FILE, scopes=GOOGLE_SCOPES, redirect_uri=REDIRECT_URI)
            #  use when we run local and do port sharing
            authorization_response = request.build_absolute_uri()
            parsed_url = urlparse(authorization_response)
            #  Change sharing port url here
            modified_url = urlunparse(parsed_url._replace(scheme='https', netloc=strip_http(os.getenv('BASE_URL'))))

            flow.fetch_token(authorization_response=modified_url)
            credentials = flow.credentials
            access_token = credentials.token
            token_expiry_time = credentials.expiry
            refresh_token = credentials.refresh_token

            user_info = fetch_data_with_access_token(access_token, 'https://www.googleapis.com/oauth2/v3/userinfo')
            email = user_info.get('email')
            if state_data.get('temp_project_id'):
                findGoogleData = GoogleDriveToken.objects.filter(user_email=email, temp_project_id=state_data.get('temp_project_id')).values_list("user_email", flat=True)
            elif state_data.get('project_id'):
                findGoogleData = GoogleDriveToken.objects.filter(user_email=email, project_id=state_data.get('project_id')).values_list("user_email", flat=True)
            else:
                findGoogleData = None

            if email in findGoogleData:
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
            if state_data.get('temp_project_id'):
                GoogleDriveToken.objects.create(
                    user_id=user,
                    access_token=access_token,
                    refresh_token=refresh_token,
                    expires_at=token_expiry_time,
                    user_email=email,
                    temp_project_id=state_data.get('temp_project_id'),
                )
            if state_data.get('project_id'):
                project_id = state_data.get('project_id')
                project = Project.objects.get(id=project_id)
                GoogleDriveToken.objects.create(
                    user_id=user,
                    project_id=project,
                    access_token=access_token,
                    refresh_token=refresh_token,
                    expires_at=token_expiry_time,
                    user_email=email,
                )

            return HttpResponse("<html><head><script>window.close();</script></head><body><h1>✅ Google Login Successful!. You may close this window.</h1></body></html>", status=status.HTTP_200_OK)
        except Exception as e:
            print("❌ Error during callback:", str(e))
            return HttpResponse(f"❌ Error during login: {str(e)}", status=400)


class GoogleDriveConnectedOrNot(APIView):
    @get_google_drive_connection_status_schema
    def get(self, request):
        try:
            project_id = request.query_params.get('project_id')
            temp_id = request.query_params.get('temp_project_id')
            if project_id:
                findGoogleData = GoogleDriveToken.objects.filter(user_id=request.user.id, project_id=project_id).values_list("user_email", flat=True)
            elif temp_id:
                findGoogleData = GoogleDriveToken.objects.filter(user_id=request.user.id, temp_project_id=temp_id).values_list("user_email", flat=True)
            else:
                findGoogleData = None
            return Response(
                {
                    "isGoogleAccountConnected": bool(findGoogleData),
                    "user_email": findGoogleData if findGoogleData else None,
                }
            )
        except GoogleDriveToken.DoesNotExist:
            return Response({"isGoogleAccountConnected": False, "user_email": None})
        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @delete_google_drive_connection_status_schema
    def delete(self, request):
        """Delete the Google Drive token for the authenticated user."""
        user_email = request.GET.get('user_email', None)
        project_id = request.query_params.get('project_id')
        temp_id = request.query_params.get('temp_project_id')
        if temp_id:
            deleted_count, _ = GoogleDriveToken.objects.filter(user_email=user_email, temp_project_id=temp_id).delete()
        elif project_id:
            deleted_count, _ = GoogleDriveToken.objects.filter(user_email=user_email, project_id=project_id).delete()

        if deleted_count == 0:
            return Response({"message": "No Google Drive connection found."}, status=status.HTTP_404_NOT_FOUND)

        return Response({"message": "Successfully disconnected from Google Drive."}, status=status.HTTP_200_OK)


class GoogleDriveAccessToken(APIView):
    @get_google_drive_access_token_schema
    def get(self, request):
        try:
            user_email = request.GET.get('user_email', None)
            if request.GET.get('temp_project_id', None):
                findGoogleData = GoogleDriveToken.objects.get(user_email=user_email, temp_project_id=request.GET.get('temp_project_id', None))
            elif request.GET.get('project_id', None):
                findGoogleData = GoogleDriveToken.objects.get(user_email=user_email, project_id=request.GET.get('project_id', None))
            else:
                findGoogleData = None
            new_access_token, error = refresh_access_token(findGoogleData.refresh_token)
            if error:
                return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)

            return Response({"access_token": new_access_token, "api_key": GOOGLE_API_KEY})
        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class GoogleDriveknowledgeBase(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_upload_google_drive_files_schema
    def post(self, request, project_id):

        drive_keys = request.data.get("googleDrivePickedFiles", [])
        replacement_preference = request.data.get("replacementPreference", None)
        try:
            project_instance = Project.objects.get(id=project_id)
            org_instance = project_instance.organization
            bill_instance = Profile.objects.get(id=org_instance.owner)
        except Project.DoesNotExist:
            return Response({"error": "Invalid project ID."}, status=status.HTTP_404_NOT_FOUND)

        plan = bill_instance.subscription

        if not plan.can_access_google_drive:
            return Response({'error': 'Your plan does not have access to Google Drive features.'}, status=status.HTTP_403_FORBIDDEN)

        file_upload_loader_msg = MESSAGES['setting.files-loader']
        plan_expired = (plan.plan_name.name == 'free' and datetime.now(timezone.utc) > bill_instance.plan_expiry_at) or bill_instance.is_plan_expired
        googleDrive_urls_instance = DataSource.objects.filter(project=project_instance, type=DataSource.GoogleDrive)
        drive_list_names = list(googleDrive_urls_instance.values_list('name', flat=True))
        if plan_expired is True:
            request.session['Expired'] = MESSAGES['plan-expired']
            file_error = request.session.pop('Expired', None)
            context = {
                'error': file_error,
                'project': project_id,
                'file_upload_loader_msg': file_upload_loader_msg,
            }
            return Response(context, status=status.HTTP_400_BAD_REQUEST)
        elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
            return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            res = extract_and_load_from_gdrive(files_by_email=drive_keys, existing_files_list=drive_list_names, request_user=request.user, project_instance=project_instance, bill_instance=bill_instance, replacement_preference=replacement_preference)
            added = res.data.get('added')
            skipped = res.data.get('skipped')
            if added == 0:
                return Response({"status": "skipped", "message": "files added successfully."}, status=status.HTTP_200_OK)
            return Response({"status": "success", "message": f"{added} files added successfully."})
        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


def extract_and_load_from_gdrive(files_by_email=None, request_user=None, project_instance=None, bill_instance=None, existing_files_list=[], replacement_preference=None):
    try:
        if isinstance(files_by_email, list):
            user_email = request_user.email if hasattr(request_user, 'email') else str(request_user)
            files_by_email = {user_email: files_by_email}

        all_results = {}
        total_added = 0
        total_skipped = 0

        # Pre-fetch tokens
        email_tokens = {}
        for email in files_by_email.keys():
            try:
                token_obj = GoogleDriveToken.objects.get(user_email=email, project_id=project_instance.id)
                access_token, error = refresh_access_token(token_obj.refresh_token)
                if access_token:
                    email_tokens[email] = {'token': access_token, 'user_obj': User.objects.get(email=email)}
                else:
                    all_results[email] = {"error": error, "added": 0, "skipped": 0, "files": []}
            except GoogleDriveToken.DoesNotExist:
                all_results[email] = {"error": "Google Drive not connected", "added": 0, "skipped": 0, "files": []}
            except User.DoesNotExist:
                email_tokens[email] = {'token': access_token, 'user_obj': request_user}

        for email, drive_keys in files_by_email.items():
            if email not in email_tokens:
                continue

            if not isinstance(drive_keys, list):
                all_results[email] = {"error": "'files' must be a list", "added": 0, "skipped": 0, "files": []}
                continue

            headers = {"Authorization": f"Bearer {email_tokens[email]['token']}"}
            results = []
            skipped = 0
            added = 0

            for item in drive_keys:
                file_id = item.get("id")
                name = item.get("name")
                mime_type = item.get("mimeType")

                try:
                    meta_url = f"https://www.googleapis.com/drive/v3/files/{file_id}?fields=size,mimeType,name"
                    meta_response = requests.get(meta_url, headers=headers)
                    if meta_response.status_code != 200:
                        results.append({"file_id": file_id, "error": "Metadata fetch failed."})
                        continue

                    meta = meta_response.json()
                    file_size = int(meta.get("size", 0))
                    if file_size > MAX_FILE_SIZE:
                        results.append({"file_id": file_id, "name": name, "error": MESSAGES['create-project.file-size-error']})
                        continue

                    # Download URL
                    if mime_type.startswith("application/vnd.google-apps"):
                        export_mime = get_export_mime(mime_type)
                        download_url = f"https://www.googleapis.com/drive/v3/files/{file_id}/export?mimeType={export_mime}"
                    else:
                        download_url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"

                    download_response = requests.get(download_url, headers=headers, stream=True)
                    if download_response.status_code != 200:
                        results.append({"file_id": file_id, "name": name, "error": "Download failed"})
                        continue

                    content_type = download_response.headers.get("Content-Type")
                    extension = mimetypes.guess_extension(content_type) or ".bin"
                    filename = f"{name}{extension}" if not name.endswith(extension) else name

                    # Handle duplicates
                    if filename in existing_files_list:
                        if replacement_preference == "Keep Both":
                            filename = generate_new_file_drive_name(filename, project_instance.id, media_root=settings.MEDIA_ROOT)
                        elif replacement_preference == "Replace":
                            folder_name = str(project_instance.id)
                            DataSource.objects.filter(project=project_instance, name=filename, type=DataSource.GoogleDrive).delete()
                        else:  # Skip
                            skipped += 1
                            results.append({"file_id": file_id, "name": filename, "status": "skipped (duplicate)"})
                            continue

                    # Save locally
                    relative_path = os.path.join(str(project_instance.id), filename)
                    full_path = os.path.join(settings.MEDIA_ROOT, relative_path)
                    os.makedirs(os.path.dirname(full_path), exist_ok=True)

                    with open(full_path, "wb") as f:
                        for chunk in download_response.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)

                                # Validate file for corruption and password protection
                    validation_result = FileValidator.validate_file(full_path, filename)

                    if validation_result['is_corrupt']:
                        error_message = "Unable to process the file"
                        data_instance = create_error_data_instance(filename, project_instance, request_user, error_message, "google_drive")
                        data_instance.save()
                        send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
                        continue

                    if validation_result['is_password_protected']:
                        error_message = "Unable to read protected file"
                        data_instance = create_error_data_instance(filename, project_instance, request_user, error_message, "google_drive")
                        data_instance.save()
                        send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
                        continue

                    # Save in DB
                    data_instance = DataSource.objects.create(
                        project=project_instance,
                        name=filename,
                        data_url=full_path,
                        crawled_status=DataSource.PENDING,
                        type=DataSource.GoogleDrive,
                        updated_at=datetime.now(),
                        created_at=datetime.now(),
                        user=email_tokens[email]['user_obj'],
                    )
                    log_event(project=project_instance, event_type=EventLog.ADDED, user=request_user, message=f'File {filename} has been added', data_source=data_instance)

                    # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                    trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                    added += 1
                    results.append({"file_id": file_id, "name": filename, "status": "uploaded"})

                except Exception as e:
                    results.append({"file_id": file_id, "name": name, "error": str(e)})

            all_results[email] = {"added": added, "skipped": skipped, "files": results}
            total_added += added
            total_skipped += skipped

        if len(all_results) == 1 and len(files_by_email) == 1:
            email_result = list(all_results.values())[0]
            return Response({"added": email_result["added"], "skipped": email_result["skipped"], "files": email_result["files"]}, status=status.HTTP_200_OK)
        else:
            return Response({"results_by_email": all_results, "added": total_added, "skipped": total_skipped}, status=status.HTTP_200_OK)

    except Exception as e:
        traceback.print_exc()
        return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def get_export_mime(mime_type):
    return {
        'application/vnd.google-apps.document': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.google-apps.spreadsheet': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.google-apps.presentation': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    }.get(mime_type, 'application/pdf')
