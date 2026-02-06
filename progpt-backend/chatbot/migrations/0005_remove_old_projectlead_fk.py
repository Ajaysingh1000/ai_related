# chatbot/migrations/0005_remove_old_projectlead_fk.py
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0004_backfill_projectlead'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='projectlead',
            name='chat_conversation',
        ),
    ]
