from django.conf import settings
from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('journal', '0006_photo_personne_visage'),
    ]

    operations = [
        migrations.AddField(
            model_name='personne',
            name='photo',
            field=models.FileField(
                blank=True,
                upload_to='personnes/%Y/%m/',
                validators=[
                    django.core.validators.FileExtensionValidator(
                        ['jpg', 'jpeg', 'png', 'webp', 'gif']
                    )
                ],
                verbose_name='photo',
            ),
        ),
        migrations.AddField(
            model_name='personne',
            name='compte',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='profils_personne',
                to=settings.AUTH_USER_MODEL,
                verbose_name='compte lié',
            ),
        ),
    ]
