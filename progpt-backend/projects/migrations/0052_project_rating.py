# Generated migration

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0051_alter_project_marketplace_public'),
    ]

    operations = [
        migrations.AddField(
            model_name='project',
            name='rating',
            field=models.DecimalField(decimal_places=1, default=0.0, max_digits=2, help_text='Agent rating (0.0 to 5.0)'),
        ),
    ]
