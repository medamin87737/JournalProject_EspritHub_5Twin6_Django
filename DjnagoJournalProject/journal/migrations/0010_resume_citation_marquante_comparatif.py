# Generated for Module 3 Ons — ResumeAI enrichissements

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('journal', '0009_sync_model_state'),
    ]

    operations = [
        migrations.AddField(
            model_name='resume',
            name='citation_marquante',
            field=models.CharField(blank=True, max_length=300, verbose_name='citation marquante'),
        ),
        migrations.AddField(
            model_name='resume',
            name='comparatif',
            field=models.JSONField(blank=True, default=dict, verbose_name='comparatif'),
        ),
        migrations.AddField(
            model_name='resume',
            name='moments_positifs',
            field=models.JSONField(blank=True, default=list, verbose_name='moments positifs'),
        ),
        migrations.AddField(
            model_name='resume',
            name='mot_justification',
            field=models.TextField(blank=True, verbose_name='justification du mot'),
        ),
        migrations.AddField(
            model_name='resume',
            name='mot_totem',
            field=models.CharField(blank=True, max_length=60, verbose_name='mot totem'),
        ),
        migrations.AddField(
            model_name='resume',
            name='sujets_recurrents',
            field=models.JSONField(blank=True, default=list, verbose_name='sujets récurrents'),
        ),
        migrations.AddField(
            model_name='resume',
            name='ton',
            field=models.CharField(blank=True, default='neutre', max_length=20, verbose_name='ton'),
        ),
        migrations.AddField(
            model_name='resume',
            name='traductions',
            field=models.JSONField(blank=True, default=dict, verbose_name='traductions'),
        ),
    ]
