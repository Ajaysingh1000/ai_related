import requests
import json
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings


class HealthCheckView(APIView):

    def get(self, request):
        # headers = {"Content-Type": "application/json"}
        # request_data = {
        #     "method": request.method,
        #     "headers": dict(request.headers),
        #     "query_params": request.query_params.dict(),
        #     "body": request.body.decode("utf-8") if request.body else None,
        # }

        # try:
        #     requests.post(
        #         'https://webhook.site/59eb0e84-1a42-40f3-a560-d26d94692c6e',
        #         data=json.dumps(
        #             {
        #                 "request": request_data,
        #                 "environment": settings.ENVIRONMENT,
        #             }
        #         ),
        #         headers=headers,
        #     )
        # except requests.RequestException as e:
        #     return Response(
        #         {"error": "Failed to send data to the webhook.", "details": str(e)},
        #         status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        #     )

        return Response({'status': 'The server is up and running.'}, status=status.HTTP_200_OK)
