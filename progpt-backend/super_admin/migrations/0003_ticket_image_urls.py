# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('super_admin', '0002_ticket_plan_name_alter_ticket_contact_type_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='ticket',
            name='image_urls',
            field=models.JSONField(blank=True, default=list),
        ),
    ]