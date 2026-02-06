import re
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from accounts.models import Organization
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from progpt_backend.custom_permissions import IsMainPlatformUser
from django.core.exceptions import ValidationError


RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']


class CheckOrganizationNameAPIView(APIView):

    def get(self, request):
        org_name = request.query_params.get("org_name", "").strip()
        subdomain = request.query_params.get("subdomain", "").strip()

        if org_name:
            org_name = ' '.join(org_name.split())
            if len(org_name) <= 3:
                return Response({"valid": False, "type": "org_name", "message": "Organization name must be longer than 3 characters."}, status=status.HTTP_400_BAD_REQUEST)
            if not re.match(r"^[a-zA-Z0-9 ]+$", org_name):
                return Response({"valid": False, "type": "org_name", "message": "Only alphanumeric characters and spaces allowed."}, status=status.HTTP_400_BAD_REQUEST)
            if org_name.lower() in RESERVED:
                return Response({"valid": False, "type": "org_name", "message": "This name is reserved."}, status=status.HTTP_400_BAD_REQUEST)
            if Organization.objects.filter(name__iexact=org_name).exists():
                return Response({"valid": False, "type": "org_name", "message": "Organization name already taken."}, status=status.HTTP_400_BAD_REQUEST)
            generated_subdomain = org_name.lower().replace(' ', '-')
            return Response({"valid": True, "type": "org_name", "message": "Organization name is available.", "subdomain": generated_subdomain}, status=status.HTTP_200_OK)

        if subdomain:
            if subdomain.lower() in RESERVED:
                return Response({"valid": False, "type": "subdomain", "message": "This subdomain is reserved."}, status=status.HTTP_400_BAD_REQUEST)
            if Organization.objects.filter(subdomain=subdomain).exists():
                return Response({"valid": False, "type": "subdomain", "message": "Subdomain already taken."}, status=status.HTTP_400_BAD_REQUEST)
            return Response({"valid": True, "type": "subdomain", "message": "Subdomain is available."}, status=status.HTTP_200_OK)

        return Response({"valid": False, "message": "Provide either org_name or subdomain."}, status=status.HTTP_400_BAD_REQUEST)


class UpdateOrganizationAPIView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def post(self, request, organization_id):
        try:
            org_name = request.data.get("name", "").strip()
            subdomain = request.data.get("subdomain", "").strip()

            if not organization_id:
                return Response({"success": False, "message": "Organization ID is required."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                organization = Organization.objects.get(id=organization_id)
            except Organization.DoesNotExist:
                return Response({"success": False, "message": "Organization not found."}, status=status.HTTP_404_NOT_FOUND)

            if organization.owner != request.user.profile.id:
                return Response({"success": False, "message": "Only the owner can update organization details."}, status=status.HTTP_403_FORBIDDEN)

            if org_name:
                org_name = ' '.join(org_name.split())
                if len(org_name) <= 3:
                    return Response({"success": False, "message": "Organization name must be longer than 3 characters."}, status=status.HTTP_400_BAD_REQUEST)
                if not re.match(r"^[a-zA-Z0-9 ]+$", org_name):
                    return Response({"success": False, "message": "Only alphanumeric characters and spaces allowed."}, status=status.HTTP_400_BAD_REQUEST)
                if org_name.lower() in RESERVED:
                    return Response({"success": False, "message": "This name is reserved."}, status=status.HTTP_400_BAD_REQUEST)
                if Organization.objects.filter(name__iexact=org_name).exclude(id=organization_id).exists():
                    return Response({"success": False, "message": "Organization name already taken."}, status=status.HTTP_400_BAD_REQUEST)
                organization.name = org_name

            if subdomain:
                if subdomain.lower() in RESERVED:
                    return Response({"success": False, "message": "This subdomain is reserved."}, status=status.HTTP_400_BAD_REQUEST)
                if Organization.objects.filter(subdomain=subdomain).exclude(id=organization_id).exists():
                    return Response({"success": False, "message": "Subdomain already taken."}, status=status.HTTP_400_BAD_REQUEST)
                organization.subdomain = subdomain

            organization.save(update_fields=['name', 'subdomain'])
            return Response({"success": True, "message": "Organization updated successfully."}, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            # Log the actual error for debugging
            import logging

            logger = logging.getLogger(__name__)
            logger.error(f"Unexpected error updating organization {organization_id}: {str(e)}")
            return Response({"success": False, "message": "An unexpected error occurred."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
