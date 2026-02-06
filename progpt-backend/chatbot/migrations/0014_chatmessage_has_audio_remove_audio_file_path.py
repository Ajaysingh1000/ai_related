# Generated migration

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0013_chatmessage_audio_file_path'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatmessage',
            name='has_audio',
            field=models.BooleanField(default=False),
        ),
        migrations.RemoveField(
            model_name='chatmessage',
            name='audio_file_path',
        ),
    ]
