from rest_framework import serializers
from accounts.models import PlansAndFeature, Profile, Organization, FeatureAccess, OrganizationMember
from super_admin.models import Ticket
from django.contrib.auth.models import User
from projects.models import ProjectSetting


class PlansAndFeatureSerializer(serializers.ModelSerializer):
    user_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = PlansAndFeature
        fields = '__all__'


class FeatureAccessSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source='plan_name.name', read_only=True)
    plan_name_id = serializers.IntegerField(write_only=True, required=False)
    price = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = FeatureAccess
        fields = '__all__'


class ProfileSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_first_name = serializers.CharField(source='user.first_name', read_only=True)
    user_last_name = serializers.CharField(source='user.last_name', read_only=True)
    user_created_at = serializers.DateTimeField(source='user.date_joined', read_only=True)
    last_login = serializers.DateTimeField(source='user.last_login', read_only=True)
    owned_organization = serializers.SerializerMethodField()
    subscription = FeatureAccessSerializer(required=False)
    agent_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Profile
        exclude = ["is_account_deleted", "can_share_chat", "last_selected_organization", "created_organization", "user"]

    def get_owned_organization(self, obj):
        if obj.created_organization:
            return {'id': str(obj.created_organization.id), 'name': obj.created_organization.name, 'member_count': max(0, getattr(obj, 'member_count', 0) - 1)}  # Exclude the owner themselves
        return None

    def update(self, instance, validated_data):
        subscription_data = validated_data.pop('subscription', None)
        instance = super().update(instance, validated_data)

        if subscription_data:
            feature_access, created = FeatureAccess.objects.get_or_create(profile_user=instance)
            for field, value in subscription_data.items():
                setattr(feature_access, field, value)
            feature_access.save()

        return instance


class OrganizationMemberSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.user.email', read_only=True)
    user_first_name = serializers.CharField(source='user.user.first_name', read_only=True)
    user_last_name = serializers.CharField(source='user.user.last_name', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)

    class Meta:
        model = OrganizationMember
        exclude = ['user']


class TicketSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='profile.user.email', read_only=True)
    user_name = serializers.CharField(source='profile.user.get_full_name', read_only=True)

    class Meta:
        model = Ticket
        fields = '__all__'


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = '__all__'


class SuperAdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'password', 'is_active', 'date_joined']
        extra_kwargs = {'password': {'write_only': True}}

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user


class SuperAdminUserUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    password = serializers.CharField(write_only=True, required=False)
    old_password = serializers.CharField(write_only=True, required=False)
    first_name = serializers.CharField(required=False)
    last_name = serializers.CharField(required=False)


class SuperAdminAgentSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=50, min_length=6)
    custom_persona = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    custom_persona_type = serializers.CharField(max_length=50, required=False, allow_blank=True, allow_null=True)
    tags = serializers.ListField(child=serializers.CharField(max_length=50), required=False, default=list)

    def validate_project_name(self, value):
        if len(value) < 6 or len(value) > 50:
            raise serializers.ValidationError('Agent name must be between 6 and 50 characters')
        return value


class GrantSuperAgentAccessSerializer(serializers.Serializer):
    agent_id = serializers.UUIDField(required=True)
    org_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list, max_length=100)
    plan_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list, max_length=50)
    visible_to_all = serializers.BooleanField(required=False, allow_null=True)

    def validate(self, data):
        if not any([data.get('org_ids'), data.get('plan_ids'), data.get('is_marketplace_visible') is not None]):
            raise serializers.ValidationError('At least one of org_ids, plan_ids, or is_marketplace_visible must be provided')
        return data


class UpdateProjectSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectSetting
        exclude = ['id', 'project']
