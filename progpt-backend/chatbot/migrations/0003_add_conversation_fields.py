# chatbot/migrations/0003_add_conversation_fields.py
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0002_leaduser_created_at'),
    ]

    operations = [
        # 1) add the new FK (nullable) on ChatConversation
        migrations.AddField(
            model_name='chatconversation',
            name='project_lead',
            field=models.ForeignKey(
                'chatbot.ProjectLead',
                on_delete=django.db.models.deletion.SET_NULL,
                null=True,
                blank=True,
                help_text='Project Lead of conversation',
            ),
        ),
        # 2) all your other ChatConversation adds/Alters
        migrations.AddField(
            model_name='chatconversation',
            name='channel',
            field=models.CharField(
                max_length=20,
                default='internal',
                choices=[
                    ('chat_page', 'Chat Page'),
                    ('chat_box', 'Chat Box'),
                    ('teams', 'MS Teams'),
                    ('whatsapp', 'WhatsApp'),
                    ('slack', 'Slack'),
                    ('internal', 'ProGpt Internal'),
                ],
            ),
        ),
        migrations.AddField(
            model_name='chatconversation',
            name='is_external',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='chatconversation',
            name='sentiment',
            field=models.JSONField(default=dict, blank=True, null=True),
        ),
        migrations.AddField(
            model_name='chatconversation',
            name='status',
            field=models.CharField(
                max_length=20,
                blank=True,
                choices=[
                    ('live', 'Live'),
                    ('completed', 'Completed'),
                    ('session_out', 'Session Out'),
                ],
            ),
        ),
        migrations.AddField(
            model_name='chatconversation',
            name='summary',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='chatconversation',
            name='conversation_name',
            field=models.CharField(
                max_length=5000,
                help_text='Title or Name of conversation',
            ),
        ),
        migrations.AlterField(
            model_name='chatconversation',
            name='name_show',
            field=models.CharField(
                max_length=5000,
                help_text='User name of conversation (user_name | Anonymous | lead_user_name)',
            ),
        ),
        # 3) (Optional) if you want to keep channel_conversation_id here, you can,
        #    otherwise leave it as its own 0004.
        migrations.AddField(
            model_name='chatconversation',
            name='channel_conversation_id',
            field=models.UUIDField(blank=True, null=True),
        ),
    ]
