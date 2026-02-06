from django.db import models
from projects.models import Project


class LeadType(models.TextChoices):
    HOT = "hot", "Hot"
    WARM = "warm", "Warm"
    COLD = "cold", "Cold"


class LeadNotification(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="lead_notifications")
    email = models.EmailField()
    lead_types = models.ManyToManyField("LeadTypeOption")  # Many-to-Many for multiple lead types
    is_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    time_period = models.CharField(null=True, blank=True, default="1_days")
    last_sent_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Notification for {self.email} - {', '.join(self.lead_types.values_list('name', flat=True))}"


class LeadTypeOption(models.Model):
    name = models.CharField(max_length=20, choices=LeadType.choices, unique=True)

    def __str__(self):
        return self.get_name_display()
