from projects.models import GoogleDriveToken, MicrosoftToken
from projects.models import DataSource, ProjectSetting
import random
import string


def delete_temp_data_from_google_drive_and_onedrive():
    try:
        google_deleted_count, _ = GoogleDriveToken.objects.filter(temp_project_id__isnull=False).delete()
        microsoft_deleted_count, _ = MicrosoftToken.objects.filter(temp_project_id__isnull=False).delete()
    except Exception as e:
        print(e)


def is_deleting_last_datasource(project_id):
    """
    Checks if the data source being deleted is the last one,
    """
    data_source_count = DataSource.objects.filter(project=project_id).count()
    project_setting = ProjectSetting.objects.get(project=project_id)

    is_last_data_source = (data_source_count - 1) == 0

    has_active_features = project_setting.mobile_bot_enabled or project_setting.is_sharing_enabled or project_setting.is_embedded_enabled or project_setting.is_slack_integrated or project_setting.is_team_integrated
    return is_last_data_source and has_active_features


def generate_captcha_code(length=6):
    import secrets
    chars = string.ascii_letters + string.digits
    return ''.join(secrets.choice(chars) for _ in range(length))
