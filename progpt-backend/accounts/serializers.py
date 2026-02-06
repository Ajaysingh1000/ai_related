import re

from rest_framework import serializers
from django.contrib.auth.models import User

from progpt_backend.utils import split_name
from projects.models import DataSource
from progpt_backend.utils import get_response_messages
from accounts.models import Profile, OrganizationMember, Organization, MicrosoftAppConfigSSO, MicrosoftAppConfigSSOUser, CaptchaConfig
from django.contrib.auth.hashers import check_password
from django.conf import settings
from super_admin.models import Ticket

MESSAGES = get_response_messages()


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    username = serializers.CharField(required=False)
    full_name = serializers.CharField(required=True)
    invitation_token = serializers.CharField(required=False, allow_blank=True)
    org_name = serializers.CharField(required=False, allow_blank=True)
    org_name_generated = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = User
        fields = '__all__'

    def validate_org_name(self, org_name):
        # Remove extra whitespace
        org_name = ' '.join(org_name.split())

        # Minimum length
        if len(org_name) <= 3:
            raise serializers.ValidationError('Organization name must be longer than 3 characters.')

        # Allowed characters
        if not re.match(r"^[a-zA-Z0-9 ']+$", org_name):
            raise serializers.ValidationError('Only alphanumeric characters, spaces, and apostrophes allowed.')

        # Reserved names
        RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']
        if org_name.lower() in RESERVED:
            raise serializers.ValidationError('This name is reserved.')

        # Uniqueness
        if Organization.objects.filter(name__iexact=org_name).exists():
            raise serializers.ValidationError('Organization name already taken.')

        return org_name

    def validate(self, attrs):
        invitation_token = attrs.get('invitation_token')
        org_name = attrs.get('org_name')
        email = attrs.get('email')

        if invitation_token and not org_name:
            # base name from email
            base_name = email.split('@')[0]

            # replace invalid chars with space
            base_name = re.sub(r"[^a-zA-Z0-9 ']", " ", base_name)
            base_name = ' '.join(base_name.split())

            # ensure uniqueness
            org_cnt = Organization.objects.filter(name__istartswith=base_name).count()

            if org_cnt > 0:
                base_name = f"{base_name}{org_cnt + 1}"

            attrs['org_name'] = base_name
            attrs['org_name_generated'] = True

        return attrs

    def validate_password(self, password):
        password_len = len(password)

        if password_len < 8:
            raise serializers.ValidationError('Password length is too small. Must be at least 8 characters.')
        elif password_len > 40:
            raise serializers.ValidationError('Password length is too long. Must be less than 40 characters.')

        if not re.search(r'[a-z]', password):
            raise serializers.ValidationError('Password must contain at least one lowercase letter.')
        if not re.search(r'[A-Z]', password):
            raise serializers.ValidationError('Password must contain at least one uppercase letter.')
        if not re.search(r'[0-9]', password):
            raise serializers.ValidationError('Password must contain at least one digit.')
        if not re.search(r'[!@#$%^&*]', password):
            raise serializers.ValidationError('Password must contain at least one special character (!, @, #, $, %, ^, &, *)')

        return password

    def create(self, validated_data):
        first_name, last_name = split_name(validated_data['full_name'])
        user = User(
            email=validated_data['email'].lower(),
            username=validated_data['email'].lower(),
            first_name=first_name,
            last_name=last_name,
            is_active=False,
        )
        user.set_password(validated_data['password'])
        user.save()
        return user


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = '__all__'


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True)

    def validate(self, data):
        email = data.get('email', '')
        password = data.get('password', '')

        if email == '':
            raise serializers.ValidationError({'error': MESSAGES.get('require.email')})
        elif password == '':
            raise serializers.ValidationError({'error': MESSAGES.get('require.password')})

        return data


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)

    def validate(self, data):
        email = data.get('email', '')
        if email == '':
            raise serializers.ValidationError({'error': MESSAGES.get('require.email')})
        return data


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data['new_password'] != data['confirm_password']:
            raise serializers.ValidationError('The new password and confirm password do not match.')
        return data

    def save(self, user):
        user.set_password(self.validated_data['new_password'])
        user.save()
        return user


class ProfileSecurityBodySerializer(serializers.Serializer):
    old_password = serializers.CharField()
    new_password = serializers.CharField()
    confirm_password = serializers.CharField()


class DataSourceModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        fields = '__all__'


class OrganizationMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationMember
        fields = '__all__'


class MemberUserSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=True)


class AddMembersSerializer(serializers.Serializer):
    # emails = serializers.ListField(child=serializers.EmailField(), required=True, allow_empty=False)
    users = serializers.ListField(child=MemberUserSerializer(), required=True, allow_empty=False)

    role = serializers.ChoiceField(
        choices=[OrganizationMember.ADMIN, OrganizationMember.USER, OrganizationMember.OWNER, OrganizationMember.END_USER],
        allow_blank=False,
        required=True,
        error_messages={'invalid_choice': 'Invalid role. Please select admin, user, or end_user.'},
    )


# class AddMemberToOrganizationSerializer(serializers.Serializer):
#     emails = serializers.ListField(child=serializers.EmailField(), required=True, allow_empty=False)
#     role = serializers.ChoiceField(
#         choices=[OrganizationMember.ADMIN, OrganizationMember.USER, OrganizationMember.OWNER],
#         allow_blank=False,
#         required=True,
#         error_messages={'invalid_choice': 'Invalid role. Please select either admin or user.'},
#     )


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = '__all__'


class RoleUpdateSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=True)

    class Meta:
        model = OrganizationMember
        fields = ['id', 'role']


class MemberLimitValidationSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


class AccountDeactivationSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)

    def validate_password(self, password):
        user = self.context['request'].user
        if not check_password(password, user.password):
            raise serializers.ValidationError('Incorrect password. Please try again.')
        return password


class MicrosoftAppConfigSSOSerializer(serializers.ModelSerializer):

    class Meta:
        model = MicrosoftAppConfigSSO
        fields = '__all__'
        read_only_fields = ['organization']


class MicrosoftAppConfigSSOUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = MicrosoftAppConfigSSOUser
        fields = '__all__'


class OrganizationDetailsSerializer(serializers.ModelSerializer):
    domain = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ['name', 'subdomain', 'domain']

    def get_domain(self, obj):
        return str(settings.CONVERSATION_FRONTEND_URL).split('//')[1]

    def validate_name(self, value):
        RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']
        if value:
            value = ' '.join(value.split())
            if len(value) <= 3:
                raise serializers.ValidationError("Organization name must be longer than 3 characters.")
            if not re.match(r"^[a-zA-Z0-9 ']+$", value):
                raise serializers.ValidationError("Only alphanumeric characters, spaces, and apostrophes allowed.")
            if value.lower() in RESERVED:
                raise serializers.ValidationError("This name is reserved.")
            if Organization.objects.filter(name__iexact=value).exclude(id=self.instance.id if self.instance else None).exists():
                raise serializers.ValidationError("Organization name already taken.")
        return value

    def validate_subdomain(self, value):
        RESERVED = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']
        if value:
            if value.lower() in RESERVED:
                raise serializers.ValidationError("This subdomain is reserved.")
            if Organization.objects.filter(subdomain=value).exclude(id=self.instance.id if self.instance else None).exists():
                raise serializers.ValidationError("Subdomain already taken.")
        return value


class TicketSerializer(serializers.ModelSerializer):
    phone_number = serializers.CharField(required=False, max_length=20)
    organization_id = serializers.CharField(required=True)
    title = serializers.CharField(required=False, max_length=200, allow_blank=True)
    plan_name = serializers.CharField(required=False, max_length=20, allow_blank=True)
    image_urls = serializers.ListField(required=False, read_only=True)

    class Meta:
        model = Ticket
        fields = ['id', 'title', 'description', 'contact_type', 'phone_number', 'organization_id', 'plan_name', 'image_urls', 'created_at']
        read_only_fields = ['id', 'created_at', 'image_urls']


class OrganizationCaptchaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CaptchaConfig
        fields = ['is_captcha_enabled']
        read_only_fields = ['organization']


class PublicContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100, required=True)
    email = serializers.EmailField(required=True)
    contact_number = serializers.CharField(max_length=20, required=False, allow_blank=True)
    subject = serializers.CharField(max_length=200, required=True)
    message = serializers.CharField(required=True)
