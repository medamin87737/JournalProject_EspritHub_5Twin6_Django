from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone


class Migration(migrations.Migration):

    dependencies = [
        ('journal', '0011_merge_20261026_2255'),
    ]

    operations = [
        migrations.AddField(
            model_name='personne',
            name='relation',
            field=models.CharField(
                blank=True,
                choices=[
                    ('famille', 'Famille'),
                    ('ami', 'Ami(e)'),
                    ('proche', 'Proche'),
                    ('collegue', 'Collègue'),
                    ('autre', 'Autre'),
                ],
                default='autre',
                max_length=20,
                verbose_name='relation',
            ),
        ),
        migrations.AddField(
            model_name='album',
            name='personne',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='albums_auto',
                to='journal.personne',
                verbose_name='personne (album auto)',
            ),
        ),
        migrations.AddField(
            model_name='album',
            name='est_auto',
            field=models.BooleanField(default=False, verbose_name='album automatique'),
        ),
        migrations.AddField(
            model_name='photo',
            name='miniature',
            field=models.FileField(blank=True, upload_to='photos/thumbs/%Y/%m/', verbose_name='miniature'),
        ),
        migrations.AddField(
            model_name='photo',
            name='date_prise',
            field=models.DateField(blank=True, default=timezone.localdate, null=True, verbose_name='date'),
        ),
        migrations.AddField(
            model_name='visagedetecte',
            name='statut',
            field=models.CharField(
                choices=[
                    ('auto', 'Suggestion auto'),
                    ('valide', 'Validé'),
                    ('rejete', 'Rejeté'),
                ],
                default='auto',
                max_length=12,
                verbose_name='statut',
            ),
        ),
    ]
