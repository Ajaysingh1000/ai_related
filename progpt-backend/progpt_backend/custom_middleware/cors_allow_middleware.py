import os
from django.conf import settings
from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from projects.models import Project, ProjectSetting
from urllib.parse import urlparse
import re
import tldextract
from super_admin.models import SuperAgentMap


FRONTEND_URL = os.getenv('FRONTEND_URL')


class CustomCORSMiddleware(MiddlewareMixin):

    def is_subdomain_allowed(self, origin, allowed_primary_domains):
        """
        Check if the origin's primary domain is in the allowed list.
        Example: origin = 'https://admin.learnify.ing' → allow if 'learnify.ing' in allowed_primary_domains
        """
        if not origin:
            return False

        try:
            parsed = tldextract.extract(origin)
            primary_domain = f"{parsed.domain}.{parsed.suffix}"
            return primary_domain in allowed_primary_domains
        except Exception:
            return False

    def process_response(self, request, response):

        if not request.path.startswith("/projects/project-setting"):
            return response

        if request.path.startswith("/projects/context-response"):
            return response

        origin = request.headers.get("origin")

        app_origin = request.headers.get("X-Requested-With", 'Not-Available')

        # This line was added to specify the iOS app bundle ID
        user_agent_string = request.META.get('HTTP_USER_AGENT', 'Not-Available')
        embedded_app = ''
        path = request.path

        uuid = re.search(r'[0-9a-fA-F\-]{36}', path)
        if uuid:
            uuid = uuid.group(0)

            if uuid:
                project_instance = Project.objects.get(id=uuid)

                # Handle super admin agents
                if project_instance.is_sa_agent and project_instance.is_active:
                    org_id = request.GET.get('org_id')
                    if not org_id:
                        return JsonResponse({'error': 'org_id is required'}, status=400)

                    try:
                        agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=org_id)
                        custom_settings = agent_map.custom_settings
                        raw_urls = custom_settings.embedded_website or []
                        embedded_app = custom_settings.embed_app_name or []
                    except SuperAgentMap.DoesNotExist:
                        return JsonResponse({'error': 'Agent not found in the organization'}, status=404)
                else:
                    # Handle regular projects
                    project_setting_instance = ProjectSetting.objects.get(project=project_instance)
                    raw_urls = project_setting_instance.embedded_website or []
                    embedded_app = project_setting_instance.embed_app_name or []

                embedded_urls = []
                allowed_primary_domains = []
                for item in raw_urls:
                    is_sub_domain_enabled = False
                    if isinstance(item, dict) and "url" in item:
                        url = item["url"]
                        is_sub_domain_enabled = item.get('is_sub_domain_enabled', False)
                    elif isinstance(item, str):
                        url = item.strip().strip('"')  # remove any surrounding quotes
                    else:
                        continue

                    # Normalize and ensure https://
                    if not url.startswith(("http://", "https://")):
                        url = f"https://{url}"

                    if url:
                        embedded_urls.append(url)

                    if is_sub_domain_enabled and not project_instance.is_sa_agent:
                        project_setting_instance = ProjectSetting.objects.get(project=project_instance)
                        if project_setting_instance.sub_domain:
                            allowed_primary_domains.extend(project_setting_instance.sub_domain)
        allowed_origins = list(set(settings.CORS_ALLOWED_ORIGINS + embedded_urls))
        if isinstance(embedded_app, list) and len(embedded_app) != 0:
            app_names = [item['app_name'] for item in embedded_app if 'app_name' in item]
            allowed_origins.extend(app_names)

        if origin in allowed_origins or app_origin in allowed_origins or user_agent_string in allowed_origins or self.is_subdomain_allowed(origin, allowed_primary_domains):
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, PATCH"
            response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
            response["Access-Control-Allow-Credentials"] = "true"

        # Handle preflight requests (OPTIONS)
        if request.method == "OPTIONS":
            response.status_code = 204
            response.content = b''

        return response
