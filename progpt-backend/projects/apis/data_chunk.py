from rest_framework.views import APIView
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.db.models import Case, When, Value, IntegerField

from projects.models import DataSource, DataChunkProcess, BucketData
from projects.serializers import DataSourceModelSerializers, DataChunkModelSerializers
from projects.swagger import get_suburls_schema
from progpt_backend.custom_permissions import IsMainPlatformUser


class SubURLs(APIView):
    # authentication_classes = [MainPlatformJWTAuthentication]
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    @get_suburls_schema
    def get(self, request, id):
        # Check if bucket ID (AWS S3) or integer DataSource ID
        try:
            int_id = int(id)
            # Non-AWS S3 - return data chunk process
            base_query = DataChunkProcess.objects.filter(data_source__pk=int_id)
            list = (
                base_query.exclude(status__in=[DataChunkProcess.ERROR, DataChunkProcess.SKIPPED])
                .order_by('-updated_at')
                .order_by(
                    Case(
                        When(status=DataChunkProcess.OK, then=Value(0)),
                        When(status=DataChunkProcess.CRAWLED, then=Value(1)),
                        When(status=DataChunkProcess.READY, then=Value(2)),
                        default=Value(3),
                        output_field=IntegerField(),
                    )
                )
            )
            serializer = DataChunkModelSerializers(list, many=True)
        except ValueError:
            # String ID - BucketData query (always AWS S3)
            filtered_sources = DataSource.objects.filter(bucket_data__id=id, crawled_status__in=[DataSource.OK, DataSource.IN_PROGRESS, DataSource.READY]).order_by('-updated_at')
            serializer = DataSourceModelSerializers(filtered_sources, many=True)

        return Response(
            {
                'title': 'suburls',
                'data': serializer.data,
            },
            status=status.HTTP_200_OK,
        )
