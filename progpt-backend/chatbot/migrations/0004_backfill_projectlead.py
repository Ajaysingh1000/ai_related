# chatbot/migrations/0004_backfill_projectlead.py
from django.db import migrations


def forwards(apps, schema_editor):
    ProjectLead = apps.get_model('chatbot', 'ProjectLead')
    ChatConversation = apps.get_model('chatbot', 'ChatConversation')

    for lead in ProjectLead.objects.all():
        # if the old FK was pointing at a conversation, set the reverse
        cid = getattr(lead, 'chat_conversation_id', None)
        if cid:
            try:
                cc = ChatConversation.objects.get(pk=cid)
            except ChatConversation.DoesNotExist:
                continue
            cc.project_lead = lead
            cc.save(update_fields=['project_lead'])


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0003_add_conversation_fields'),
    ]

    operations = [
        migrations.RunPython(forwards, reverse_code=migrations.RunPython.noop),
    ]
