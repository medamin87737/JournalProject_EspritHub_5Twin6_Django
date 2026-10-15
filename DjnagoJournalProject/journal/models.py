from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

PHOTO_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif']
AUDIO_EXTENSIONS = ['webm', 'ogg', 'oga', 'mp3', 'm4a', 'wav', 'mp4', 'aac']


class Entry(models.Model):
    class Mood(models.TextChoices):
        RADIANT = 'rayonnant', 'Rayonnant'
        HAPPY = 'heureux', 'Heureux'
        PEACEFUL = 'paisible', 'Paisible'
        CALM = 'calme', 'Calme'
        DIFFICULT = 'difficile', 'Difficile'

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='entries')
    title = models.CharField('titre', max_length=160)
    content = models.TextField('texte', blank=True)
    mood = models.CharField('humeur', max_length=20, choices=Mood.choices, blank=True)
    entry_date = models.DateField('date du souvenir', default=timezone.localdate)
    location = models.CharField('lieu', max_length=120, blank=True)
    tags = models.CharField('étiquettes', max_length=200, blank=True)
    photo = models.FileField(
        'photo',
        upload_to='entries/photos/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(PHOTO_EXTENSIONS)],
    )
    audio = models.FileField(
        'note vocale',
        upload_to='entries/audio/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(AUDIO_EXTENSIONS)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-entry_date', '-created_at']
        verbose_name = 'entrée'
        verbose_name_plural = 'entrées'

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('journal:entry_detail', args=[self.pk])

    @property
    def tag_list(self):
        return [tag.strip().lstrip('#') for tag in self.tags.split(',') if tag.strip()]

    @property
    def word_count(self):
        return len(self.content.split())

    @property
    def reading_minutes(self):
        return max(1, round(self.word_count / 200))

    def delete(self, *args, **kwargs):
        for field in (self.photo, self.audio):
            if field:
                field.delete(save=False)
        return super().delete(*args, **kwargs)


class Reminder(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reminders')
    title = models.CharField('intitulé', max_length=160)
    note = models.TextField('précision', blank=True)
    remind_at = models.DateTimeField('date et heure')
    done = models.BooleanField('terminé', default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['done', 'remind_at']
        verbose_name = 'rappel'
        verbose_name_plural = 'rappels'

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return not self.done and self.remind_at < timezone.now()
