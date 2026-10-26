import django.core.validators
import django.db.models.deletion
import django_mongodb_backend.fields
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('journal', '0007_resume_citation_marquante_resume_comparatif_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='MusiqueGeneree',
            fields=[
                (
                    'id',
                    django_mongodb_backend.fields.ObjectIdAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name='ID'
                    ),
                ),
                ('prompt', models.TextField(blank=True, verbose_name='prompt')),
                (
                    'style',
                    models.CharField(
                        choices=[
                            ('lofi', 'Lo-fi'),
                            ('piano', 'Piano doux'),
                            ('ambient', 'Ambiant'),
                            ('energetic', 'Énergique'),
                            ('acoustic', 'Acoustique'),
                        ],
                        default='lofi',
                        max_length=20,
                        verbose_name='style',
                    ),
                ),
                (
                    'audio',
                    models.FileField(
                        blank=True,
                        upload_to='musiques/%Y/%m/',
                        validators=[
                            django.core.validators.FileExtensionValidator(
                                ['bin', 'webm', 'wav', 'mp3', 'ogg']
                            )
                        ],
                        verbose_name='audio',
                    ),
                ),
                (
                    'statut',
                    models.CharField(
                        choices=[
                            ('en_attente', 'En attente'),
                            ('en_cours', 'En cours'),
                            ('terminee', 'Terminée'),
                            ('erreur', 'Erreur'),
                        ],
                        default='en_attente',
                        max_length=20,
                        verbose_name='statut',
                    ),
                ),
                ('erreur', models.TextField(blank=True, verbose_name='erreur')),
                ('source', models.CharField(blank=True, max_length=40, verbose_name='source')),
                ('duree_secondes', models.FloatField(default=0, verbose_name='durée (s)')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                (
                    'entree',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='musiques',
                        to='journal.entreejournal',
                        verbose_name='entrée',
                    ),
                ),
            ],
            options={
                'verbose_name': 'musique générée',
                'verbose_name_plural': 'musiques générées',
                'ordering': ['-created_at'],
            },
        ),
    ]
