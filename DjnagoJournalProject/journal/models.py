from datetime import time

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

PHOTO_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif']
AUDIO_EXTENSIONS = ['webm', 'ogg', 'oga', 'mp3', 'm4a', 'wav', 'mp4', 'aac']


class Tag(models.Model):
    """Étiquette partagée entre les entrées d’un même auteur."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tags')
    name = models.CharField('nom', max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'tag'
        verbose_name_plural = 'tags'
        unique_together = [('owner', 'name')]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = self.name.strip().lstrip('#').lower()
        super().save(*args, **kwargs)


class EntreeJournal(models.Model):
    class Mood(models.TextChoices):
        RADIANT = 'rayonnant', 'Rayonnant'
        HAPPY = 'heureux', 'Heureux'
        PEACEFUL = 'paisible', 'Paisible'
        CALM = 'calme', 'Calme'
        DIFFICULT = 'difficile', 'Difficile'

    class Categorie(models.TextChoices):
        PERSONNEL = 'personnel', 'Personnel'
        FAMILLE = 'famille', 'Famille'
        TRAVAIL = 'travail', 'Travail'
        VOYAGE = 'voyage', 'Voyage'
        SANTE = 'sante', 'Santé'
        AUTRE = 'autre', 'Autre'

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='entries')
    title = models.CharField('titre', max_length=160)
    content = models.TextField('contenu', blank=True)
    mood = models.CharField('humeur', max_length=20, choices=Mood.choices, blank=True)
    entry_date = models.DateField('date', default=timezone.localdate)
    location = models.CharField('lieu', max_length=120, blank=True)
    categorie = models.CharField(
        'catégorie', max_length=20, choices=Categorie.choices, default=Categorie.PERSONNEL, blank=True
    )
    tags = models.ManyToManyField(Tag, related_name='entrees', blank=True, verbose_name='tags')
    # Champ texte conservé pour compatibilité / import ; synchronisé avec le M2M à l’enregistrement.
    tags_legacy = models.CharField('étiquettes (texte)', max_length=200, blank=True)
    est_verrouillee = models.BooleanField('verrouillée', default=False)
    pin_hash = models.CharField('code PIN (hash)', max_length=128, blank=True)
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
    # Vecteur d’embedding pour la recherche « même émotion / thème » (Gemini).
    embedding = models.JSONField('embedding', default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-entry_date', '-created_at']
        verbose_name = 'entrée de journal'
        verbose_name_plural = 'entrées de journal'

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('journal:entry_detail', args=[self.pk])

    @property
    def tag_list(self):
        if self.pk:
            names = list(self.tags.values_list('name', flat=True))
            if names:
                return names
        return [tag.strip().lstrip('#') for tag in self.tags_legacy.split(',') if tag.strip()]

    @property
    def word_count(self):
        return len(self.content.split())

    @property
    def reading_minutes(self):
        return max(1, round(self.word_count / 200))

    def set_pin(self, pin):
        self.pin_hash = make_password(str(pin)) if pin else ''
        self.est_verrouillee = bool(pin)

    def check_pin(self, pin):
        if not self.pin_hash:
            return False
        return check_password(str(pin), self.pin_hash)

    def sync_tags_from_names(self, names):
        """Crée / lie les Tag à partir d’une liste de noms."""
        cleaned = []
        for raw in names:
            name = (raw or '').strip().lstrip('#').lower()
            if name and name not in cleaned:
                cleaned.append(name)
        tag_objs = []
        for name in cleaned:
            tag, _ = Tag.objects.get_or_create(owner=self.author, name=name)
            tag_objs.append(tag)
        self.tags.set(tag_objs)
        self.tags_legacy = ', '.join(cleaned)
        EntreeJournal.objects.filter(pk=self.pk).update(tags_legacy=self.tags_legacy)

    def delete(self, *args, **kwargs):
        for field in (self.photo, self.audio):
            if field:
                field.delete(save=False)
        return super().delete(*args, **kwargs)


# Alias pour le code existant (back-office, tests, comptes).
Entry = EntreeJournal


class Reminder(models.Model):
    """Rappel ponctuel (tâche à une date/heure précise)."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reminders')
    title = models.CharField('intitulé', max_length=160)
    note = models.TextField('précision', blank=True)
    remind_at = models.DateTimeField('date et heure')
    done = models.BooleanField('terminé', default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['done', 'remind_at']
        verbose_name = 'rappel ponctuel'
        verbose_name_plural = 'rappels ponctuels'

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return not self.done and self.remind_at < timezone.now()


class Rappel(models.Model):
    """Rappel quotidien : relance l’utilisateur à une heure fixe via le cron."""

    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='rappel_quotidien')
    heure = models.TimeField('heure', default=time(21, 0))
    actif = models.BooleanField('actif', default=True)
    last_sent_on = models.DateField('dernier envoi', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'rappel quotidien'
        verbose_name_plural = 'rappels quotidiens'

    def __str__(self):
        etat = 'actif' if self.actif else 'inactif'
        return f'{self.owner} — {self.heure:%H:%M} ({etat})'


class NoteVocale(models.Model):
    """Note vocale rattachée à une entrée — transcription async (Module 2)."""

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        EN_COURS = 'en_cours', 'En cours'
        TERMINEE = 'terminee', 'Terminée'
        ERREUR = 'erreur', 'Erreur'

    class Langue(models.TextChoices):
        FR = 'fr', 'Français'
        AR = 'ar', 'Arabe'
        EN = 'en', 'English'
        AUTRE = 'autre', 'Autre'
        INCONNUE = '', 'Non détectée'

    entree = models.OneToOneField(
        EntreeJournal, on_delete=models.CASCADE, related_name='note_vocale', verbose_name='entrée'
    )
    duree_secondes = models.FloatField('durée (s)', default=0)
    langue_detectee = models.CharField(
        'langue détectée', max_length=10, choices=Langue.choices, blank=True, default=''
    )
    transcription_brute = models.TextField('transcription brute', blank=True)
    transcription_corrigee = models.TextField('transcription corrigée', blank=True)
    resume = models.TextField('résumé', blank=True)
    diarisation = models.JSONField('diarisation (locuteurs)', default=list, blank=True)
    sentiment_voix = models.JSONField('sentiment / prosodie', default=dict, blank=True)
    statut = models.CharField(
        'statut', max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE
    )
    erreur = models.TextField('message d’erreur', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'note vocale'
        verbose_name_plural = 'notes vocales'

    def __str__(self):
        return f'Note vocale ({self.get_statut_display()}) — {self.entree_id}'

    @property
    def fichier(self):
        return self.entree.audio if self.entree_id else None

    @property
    def est_prete(self):
        return self.statut == self.Statut.TERMINEE and bool(self.transcription_corrigee or self.transcription_brute)


class ImageGeneree(models.Model):
    """Illustration IA rattachée à une entrée (Module 4) — historique conservé."""

    class Style(models.TextChoices):
        AQUARELLE = 'aquarelle', 'Aquarelle'
        REALISTE = 'realiste', 'Réaliste'
        ILLUSTRATION = 'illustration', 'Illustration'

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        EN_COURS = 'en_cours', 'En cours'
        TERMINEE = 'terminee', 'Terminée'
        ERREUR = 'erreur', 'Erreur'

    entree = models.ForeignKey(
        EntreeJournal, on_delete=models.CASCADE, related_name='illustrations', verbose_name='entrée'
    )
    prompt = models.TextField('prompt')
    style = models.CharField('style', max_length=20, choices=Style.choices, default=Style.ILLUSTRATION)
    image = models.FileField(
        'image',
        upload_to='illustrations/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(['png', 'jpg', 'jpeg', 'webp'])],
    )
    statut = models.CharField('statut', max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE)
    erreur = models.TextField('erreur', blank=True)
    est_principale = models.BooleanField('illustration principale', default=False)
    source = models.CharField('source IA', max_length=40, blank=True)  # ai_horde
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'illustration IA'
        verbose_name_plural = 'illustrations IA'

    def __str__(self):
        return f'Illustration {self.get_style_display()} ({self.get_statut_display()})'

    def delete(self, *args, **kwargs):
        if self.image:
            self.image.delete(save=False)
        return super().delete(*args, **kwargs)


class Notification(models.Model):
    class Type(models.TextChoices):
        RAPPEL = 'rappel', 'Rappel'
        VOCALE = 'vocale', 'Note vocale'
        RESUME = 'resume', 'Résumé IA'
        ILLUSTRATION = 'illustration', 'Illustration IA'
        PHOTO = 'photo', 'Photo'
        SYSTEME = 'systeme', 'Système'

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    type = models.CharField('type', max_length=20, choices=Type.choices, default=Type.SYSTEME)
    message = models.CharField('message', max_length=400)
    lue = models.BooleanField('lue', default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'notification'
        verbose_name_plural = 'notifications'

    def __str__(self):
        return self.message
