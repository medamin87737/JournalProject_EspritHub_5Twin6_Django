from datetime import time

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

PHOTO_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'pic']
AUDIO_EXTENSIONS = ['webm', 'ogg', 'oga', 'mp3', 'm4a', 'wav', 'mp4', 'aac', 'bin']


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


class MusiqueGeneree(models.Model):
    """Bande-son IA inspirée de la note / transcription — 100 % gratuit."""

    class Style(models.TextChoices):
        LOFI = 'lofi', 'Lo-fi'
        PIANO = 'piano', 'Piano doux'
        AMBIENT = 'ambient', 'Ambiant'
        ENERGETIC = 'energetic', 'Énergique'
        ACOUSTIC = 'acoustic', 'Acoustique'

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        EN_COURS = 'en_cours', 'En cours'
        TERMINEE = 'terminee', 'Terminée'
        ERREUR = 'erreur', 'Erreur'

    entree = models.ForeignKey(
        EntreeJournal, on_delete=models.CASCADE, related_name='musiques', verbose_name='entrée'
    )
    prompt = models.TextField('prompt', blank=True)
    style = models.CharField('style', max_length=20, choices=Style.choices, default=Style.LOFI)
    audio = models.FileField(
        'audio',
        upload_to='musiques/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(['bin', 'webm', 'wav', 'mp3', 'ogg'])],
    )
    statut = models.CharField('statut', max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE)
    erreur = models.TextField('erreur', blank=True)
    source = models.CharField('source', max_length=40, blank=True)  # hf_musicgen | local
    duree_secondes = models.FloatField('durée (s)', default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'musique générée'
        verbose_name_plural = 'musiques générées'

    def __str__(self):
        return f'Musique {self.get_style_display()} ({self.get_statut_display()})'

    def delete(self, *args, **kwargs):
        if self.audio:
            self.audio.delete(save=False)
        return super().delete(*args, **kwargs)


class Resume(models.Model):
    """Résumé narratif d’une période (Module 3) — génération locale sans LLM pour l’instant."""

    class Type(models.TextChoices):
        JOUR = 'jour', 'Jour'
        SEMAINE = 'semaine', 'Semaine'
        MOIS = 'mois', 'Mois'

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        EN_COURS = 'en_cours', 'En cours'
        TERMINE = 'termine', 'Terminé'
        ERREUR = 'erreur', 'Erreur'

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='resumes', verbose_name='auteur'
    )
    type = models.CharField('type', max_length=20, choices=Type.choices, default=Type.JOUR)
    periode_debut = models.DateField('début de période')
    periode_fin = models.DateField('fin de période')
    contenu = models.TextField('contenu', blank=True)
    modifie_manuellement = models.BooleanField('modifié manuellement', default=False)
    statut = models.CharField('statut', max_length=20, choices=Statut.choices, default=Statut.EN_ATTENTE)
    erreur = models.TextField('erreur', blank=True)
    source = models.CharField('source', max_length=40, blank=True, default='local')
    nb_entrees = models.PositiveIntegerField('nombre d’entrées', default=0)
    ton = models.CharField('ton', max_length=20, default='neutre', blank=True)
    citation_marquante = models.CharField('citation marquante', max_length=300, blank=True)
    mot_totem = models.CharField('mot totem', max_length=60, blank=True)
    mot_justification = models.TextField('justification du mot', blank=True)
    moments_positifs = models.JSONField('moments positifs', default=list, blank=True)
    sujets_recurrents = models.JSONField('sujets récurrents', default=list, blank=True)
    comparatif = models.JSONField('comparatif', default=dict, blank=True)
    traductions = models.JSONField('traductions', default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-periode_debut', '-created_at']
        verbose_name = 'résumé'
        verbose_name_plural = 'résumés'

    def __str__(self):
        return f'Résumé {self.get_type_display()} {self.periode_debut} → {self.periode_fin}'

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse('journal:resume_detail', args=[self.pk])

    @property
    def periode_label(self):
        if self.type == self.Type.JOUR or self.periode_debut == self.periode_fin:
            return self.periode_debut.strftime('%d/%m/%Y')
        return f'{self.periode_debut.strftime("%d/%m/%Y")} – {self.periode_fin.strftime("%d/%m/%Y")}'


class AnalyseEmotion(models.Model):
    """Analyse d’humeur liée à un résumé (Module 3) — calcul local sans LLM."""

    class Sentiment(models.TextChoices):
        POSITIF = 'positif', 'Positif'
        NEUTRE = 'neutre', 'Neutre'
        NEGATIF = 'negatif', 'Négatif'
        MIXTE = 'mixte', 'Mixte'

    resume = models.OneToOneField(
        Resume, on_delete=models.CASCADE, related_name='analyse', verbose_name='résumé'
    )
    sentiment = models.CharField(
        'sentiment', max_length=20, choices=Sentiment.choices, default=Sentiment.NEUTRE
    )
    emotion_principale = models.CharField('émotion principale', max_length=40, blank=True)
    score = models.FloatField('score', default=0.0)  # 0–100
    details = models.JSONField('détails', default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'analyse émotion'
        verbose_name_plural = 'analyses émotion'

    def __str__(self):
        return f'{self.get_sentiment_display()} · {self.emotion_principale or "—"} ({self.score:.0f})'

    @property
    def emotion_label(self):
        if not self.emotion_principale:
            return ''
        return dict(EntreeJournal.Mood.choices).get(self.emotion_principale, self.emotion_principale)


class Personne(models.Model):
    """Personne identifiable dans les photos / notes vocales (Module 5)."""

    class Relation(models.TextChoices):
        FAMILLE = 'famille', 'Famille'
        AMI = 'ami', 'Ami(e)'
        PROCHE = 'proche', 'Proche'
        COLLEGUE = 'collegue', 'Collègue'
        AUTRE = 'autre', 'Autre'

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='personnes', verbose_name='auteur'
    )
    nom = models.CharField('nom', max_length=120)
    relation = models.CharField(
        'relation', max_length=20, choices=Relation.choices, default=Relation.AUTRE, blank=True
    )
    notes = models.TextField('notes', blank=True)
    photo = models.FileField(
        'photo',
        upload_to='personnes/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(PHOTO_EXTENSIONS)],
    )
    compte = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='profils_personne',
        verbose_name='compte lié',
    )
    encoding_ref = models.JSONField('encodage de référence', default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nom']
        verbose_name = 'personne'
        verbose_name_plural = 'personnes'

    def __str__(self):
        return self.nom

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse('journal:personne_detail', args=[self.pk])


class Album(models.Model):
    """Album de photos (Module 5)."""

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='albums', verbose_name='auteur'
    )
    titre = models.CharField('titre', max_length=160)
    description = models.TextField('description', blank=True)
    personne = models.ForeignKey(
        'Personne',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='albums_auto',
        verbose_name='personne (album auto)',
    )
    est_auto = models.BooleanField('album automatique', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        verbose_name = 'album'
        verbose_name_plural = 'albums'

    def __str__(self):
        return self.titre

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse('journal:album_detail', args=[self.pk])


class Photo(models.Model):
    """Photo du journal indexée pour albums / visages (Module 5)."""

    class StatutDetection(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        EN_COURS = 'en_cours', 'En cours'
        TERMINEE = 'terminee', 'Terminée'
        ERREUR = 'erreur', 'Erreur'

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='photos', verbose_name='auteur'
    )
    entree = models.ForeignKey(
        EntreeJournal,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='photos_index',
        verbose_name='entrée',
    )
    image = models.FileField(
        'image',
        upload_to='photos/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(PHOTO_EXTENSIONS)],
    )
    miniature = models.FileField(
        'miniature',
        upload_to='photos/thumbs/%Y/%m/',
        blank=True,
        validators=[FileExtensionValidator(PHOTO_EXTENSIONS)],
    )
    date_prise = models.DateField('date', default=timezone.localdate, blank=True, null=True)
    titre = models.CharField('titre', max_length=160, blank=True)
    album = models.ForeignKey(
        Album, on_delete=models.SET_NULL, null=True, blank=True, related_name='photos', verbose_name='album'
    )
    statut_detection = models.CharField(
        'statut détection', max_length=20, choices=StatutDetection.choices, default=StatutDetection.EN_ATTENTE
    )
    erreur_detection = models.TextField('erreur détection', blank=True)
    source = models.CharField('source', max_length=40, blank=True, default='local')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'photo'
        verbose_name_plural = 'photos'

    def __str__(self):
        return self.titre or f'Photo {self.pk}'

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse('journal:photo_detail', args=[self.pk])

    @property
    def has_file(self):
        if self.image:
            return True
        return bool(self.entree_id and self.entree and self.entree.photo)

    def resolve_file(self):
        if self.image:
            return self.image
        if self.entree_id and self.entree and self.entree.photo:
            return self.entree.photo
        return None


class VisageDetecte(models.Model):
    """Association « représente » : un visage d’une photo, éventuellement nommé."""

    class Statut(models.TextChoices):
        AUTO = 'auto', 'Suggestion auto'
        VALIDE = 'valide', 'Validé'
        REJETE = 'rejete', 'Rejeté'

    photo = models.ForeignKey(Photo, on_delete=models.CASCADE, related_name='visages', verbose_name='photo')
    personne = models.ForeignKey(
        Personne,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='visages',
        verbose_name='personne',
    )
    # Boîte en % de l’image (0–100) — prêt pour face_recognition plus tard
    x = models.FloatField('x %', default=10.0)
    y = models.FloatField('y %', default=10.0)
    largeur = models.FloatField('largeur %', default=30.0)
    hauteur = models.FloatField('hauteur %', default=40.0)
    confiance = models.FloatField('confiance', default=0.0)
    encoding = models.JSONField('encodage visage', default=list, blank=True)
    statut = models.CharField('statut', max_length=12, choices=Statut.choices, default=Statut.AUTO)
    est_manuel = models.BooleanField('ajout manuel', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'visage détecté'
        verbose_name_plural = 'visages détectés'

    def __str__(self):
        who = self.personne.nom if self.personne_id else 'non identifié'
        return f'Visage · {who}'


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
