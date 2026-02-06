from rest_framework import serializers
from .models import LeadNotification, LeadTypeOption
from projects.models import Project


class LeadTypeOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeadTypeOption
        fields = ["id", "name"]


class LeadNotificationSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(source="project.id", read_only=True)  # Read-only project ID
    lead_types = LeadTypeOptionSerializer(many=True)  # Handle multiple lead types

    class Meta:
        model = LeadNotification
        fields = ["id", "email", "lead_types", "is_enabled", "project_id"]

    def create(self, validated_data):
        lead_types_data = validated_data.pop("lead_types")
        notification = LeadNotification.objects.create(**validated_data)
        lead_types = [LeadTypeOption.objects.get_or_create(name=lt["name"])[0] for lt in lead_types_data]
        notification.lead_types.set(lead_types)
        return notification

    def update(self, instance, validated_data):
        lead_types_data = validated_data.pop("lead_types", None)
        if lead_types_data is not None:
            lead_types = [LeadTypeOption.objects.get_or_create(name=lt["name"])[0] for lt in lead_types_data]
            instance.lead_types.set(lead_types)
        return super().update(instance, validated_data)
