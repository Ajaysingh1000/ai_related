import json
import logging
import mimetypes
from typing import Any, Dict, List, Optional

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from channels.exceptions import StopConsumer

from progpt_backend.aws import S3
from projects.models import Project, DataSource, ProjectMember, BucketData

logger = logging.getLogger(__name__)
s3_instance = S3()


class CrawlStatusConsumer(AsyncWebsocketConsumer):
    async def connect(self) -> None:
        self.project_id = self.scope["url_route"]["kwargs"]["project_id"]
        user = self.scope["user"]

        if user.is_anonymous:
            await self.close(code=4001, reason="Authentication required")
            return

        if not await self.user_has_project_access(user):
            await self.close(code=4003, reason="Access denied or project not found")
            return

        self.group_name = f"project_crawl_status_{self.project_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        self.filters = self._parse_query_params()
        await self.send_initial_status()

    async def disconnect(self, code: int) -> None:
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        raise StopConsumer()

    async def notify_crawl_status_update(self, event: Dict[str, Any]) -> None:
        # print(f'✅✅✳️, notify function  got triggered: {event} ')
        payload = await self._get_current_crawl_status(params=self.filters, ds_id=event["ds_id"])
        # print(f'payload:: {payload}')
        if payload is None:
            return
        await self.send(text_data=json.dumps({"type": "status_update", "data": payload}))

    async def send_initial_status(self) -> None:
        try:
            data = await self._get_current_crawl_status(self.filters)
            await self.send(text_data=json.dumps({"type": "initial_status", "data": data}))
        except Exception as exc:
            logger.exception("Failed to send initial crawl status")
            await self.send(text_data=json.dumps({"type": "error", "error": str(exc)}))

    @database_sync_to_async
    def user_has_project_access(self, user) -> bool:
        try:
            project = Project.objects.get(id=self.project_id)
        except Project.DoesNotExist:
            return False

        if project.is_sa_agent:
            return True

        allowed_roles = {
            ProjectMember.ORG_ADMIN,
            ProjectMember.ORG_OWNER,
            ProjectMember.PROJECT_ADMIN,
        }

        return ProjectMember.objects.filter(
            project=project,
            user=user.profile,
            role__in=allowed_roles,
            invitation_accepted=True,
        ).exists()

    @database_sync_to_async
    def _get_current_crawl_status(self, params: Dict[str, str], ds_id: Optional[int] = None) -> List[Dict[str, Any]]:
        if params.get("types") == "":
            return []

        project_id = self.project_id
        search_name = params.get("search_name")
        types_param = params.get("types", "all")

        allowed_types = []
        if types_param != "all":
            allowed_types = [t.strip() for t in types_param.split(",") if t.strip()]
            if allowed_types:
                if not allowed_types:
                    return []

        results = []

        # --- Process non-S3 data sources ---
        non_s3_types = [t for t in allowed_types if t != DataSource.AWS_S3]
        if types_param == "all" or non_s3_types:
            non_s3_qs = DataSource.objects.filter(project_id=project_id).exclude(type=DataSource.AWS_S3).select_related('user')

            if types_param != "all":
                non_s3_qs = non_s3_qs.filter(type__in=non_s3_types)
            if search_name:
                non_s3_qs = non_s3_qs.filter(name__icontains=search_name)
            if ds_id is not None:
                non_s3_qs = non_s3_qs.filter(id=ds_id)

            for ds in non_s3_qs:
                path = ds.data_url
                if ds.type == DataSource.Uploads:
                    mime_type, _ = mimetypes.guess_type(ds.name)
                    path = s3_instance.presigned_url(ds.data_url, 'projects', 'inline', mime_type)

                results.append(
                    {
                        "data_source_id": ds.pk,
                        "bucket_id": None,
                        "name": ds.name,
                        "path": path,
                        "type": ds.type,
                        "updated_date": ds.updated_at.isoformat(),
                        "created_by": str(ds.user),
                        "crawl": str(ds.crawled_status).lower(),
                        "index": "ok",
                        "confluence_username": ds.confluence_username,
                        "confluence_api_key": ds.confluence_api_key,
                        "is_fetch_attachments_enabled": ds.is_fetch_attachments_enabled,
                        "auto_crawl_time": ds.auto_crawl_time or "never",
                        "error_message": ds.error_message or "",
                    }
                )

        # --- Process S3 buckets ---
        if types_param == "all" or DataSource.AWS_S3 in allowed_types:
            bucket_qs = BucketData.objects.filter(project_id=project_id, is_active=True).select_related('user')
            if search_name:
                bucket_qs = bucket_qs.filter(bucket_name__icontains=search_name)

            if ds_id is not None:
                try:
                    s3_ds = DataSource.objects.get(pk=ds_id, type=DataSource.AWS_S3)
                    if s3_ds.bucket_data_id:
                        bucket_qs = bucket_qs.filter(id=s3_ds.bucket_data_id)
                    else:
                        bucket_qs = bucket_qs.none()
                except DataSource.DoesNotExist:
                    bucket_qs = bucket_qs.none()

            for bucket in bucket_qs:
                bucket_sources = DataSource.objects.filter(bucket_data=bucket)
                if not bucket_sources.exists():
                    continue

                statuses = list(bucket_sources.values_list('crawled_status', flat=True))
                crawl_status = DataSource.OK
                if DataSource.IN_PROGRESS in statuses:
                    crawl_status = DataSource.IN_PROGRESS
                elif DataSource.PENDING in statuses:
                    crawl_status = DataSource.PENDING
                elif DataSource.ERROR in statuses:
                    crawl_status = DataSource.ERROR

                latest_source = bucket_sources.order_by('-updated_at').first()

                error_message = ""
                if crawl_status == DataSource.ERROR:
                    error_source = bucket_sources.filter(crawled_status=DataSource.ERROR, error_message__isnull=False).order_by('-updated_at').first()
                    if error_source:
                        error_message = error_source.error_message

                results.append(
                    {
                        "data_source_id": str(bucket.id),
                        "bucket_id": str(bucket.id),
                        "name": bucket.bucket_name,
                        "path": None,
                        "type": DataSource.AWS_S3,
                        "updated_date": latest_source.updated_at.isoformat(),
                        "created_by": str(bucket.user) if bucket.user else None,
                        "crawl": crawl_status.lower(),
                        "index": "ok",
                        "confluence_username": None,
                        "confluence_api_key": None,
                        "is_fetch_attachments_enabled": False,
                        "auto_crawl_time": "never",
                        "error_message": error_message,
                        "is_update_crawl_for_s3": bucket_sources.first().is_update_auto_crawl
                    }
                )

        # --- Sort final combined results ---
        results.sort(key=lambda x: x['updated_date'], reverse=True)

        return results

    async def receive(self, text_data: str) -> None:
        data = json.loads(text_data)
        if data.get("type") == "set_filters":
            raw_types = data.get("types", "")
            if isinstance(raw_types, list):
                raw_types = ",".join(str(t).strip() for t in raw_types)
            self.filters = {
                "search_name": str(data.get("search_name", "")).strip(),
                "types": str(raw_types).strip(),
            }
            await self.send_initial_status()

    def _parse_query_params(self) -> Dict[str, str]:
        query_string = self.scope.get("query_string", b"").decode()
        params = {}
        if query_string:
            for chunk in query_string.split("&"):
                if "=" not in chunk:
                    continue
                k, v = chunk.split("=", 1)
                params[k] = v
        return {
            "search_name": params.get("search_name", ""),
            "types": params.get("types", "all"),
        }
