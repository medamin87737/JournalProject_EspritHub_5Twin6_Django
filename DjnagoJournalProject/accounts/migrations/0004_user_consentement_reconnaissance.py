from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_sync_model_state'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='consentement_reconnaissance_faciale',
            field=models.BooleanField(
                default=False,
                help_text='Requis pour détecter et encoder les visages (RGPD).',
                verbose_name='consentement reconnaissance faciale',
            ),
        ),
    ]
