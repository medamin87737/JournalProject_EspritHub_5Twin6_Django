from django import forms

from accounts.forms import StyledFormMixin

from .models import Album, EntreeJournal, Personne, Photo, Rappel, Reminder, Resume, VisageDetecte

MAX_PHOTO_MB = 10
MAX_AUDIO_MB = 25


class EntryForm(StyledFormMixin, forms.ModelForm):
    tags_input = forms.CharField(
        label='Tags',
        required=False,
        help_text='Séparez les tags par des virgules : famille, voyage, gratitude.',
    )
    remove_photo = forms.BooleanField(label='Retirer la photo actuelle', required=False)
    remove_audio = forms.BooleanField(label='Retirer la note vocale actuelle', required=False)
    pin = forms.CharField(
        label='Code PIN (4 à 6 chiffres)',
        required=False,
        max_length=6,
        min_length=4,
        widget=forms.PasswordInput(attrs={'inputmode': 'numeric', 'autocomplete': 'new-password'}),
        help_text='Laissez vide pour une entrée non verrouillée. Remplissez pour verrouiller.',
    )
    clear_pin = forms.BooleanField(label='Retirer le verrouillage PIN', required=False)

    class Meta:
        model = EntreeJournal
        fields = (
            'title',
            'entry_date',
            'mood',
            'categorie',
            'content',
            'location',
            'photo',
            'audio',
        )
        widgets = {
            'entry_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'mood': forms.RadioSelect,
            'categorie': forms.Select,
            'content': forms.Textarea(attrs={'rows': 10, 'dir': 'auto'}),
            'photo': forms.FileInput(attrs={'accept': 'image/*'}),
            'audio': forms.FileInput(attrs={'accept': 'audio/*'}),
        }
        help_texts = {
            'photo': f'JPG, PNG, WEBP ou GIF — {MAX_PHOTO_MB} Mo maximum.',
            'audio': f'Enregistrez directement ou importez un fichier audio — {MAX_AUDIO_MB} Mo maximum.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['title'].required = False
        self.fields['mood'].required = False
        self.fields['mood'].choices = [c for c in self.fields['mood'].choices if c[0]] + [('', 'Non précisée')]
        self.fields['categorie'].required = False
        self.fields['title'].widget.attrs.update({'placeholder': 'Donnez un titre à ce moment…'})
        self.fields['content'].widget.attrs.update({'placeholder': 'Écrivez librement ici…'})
        self.fields['location'].widget.attrs.update({'placeholder': 'ex. Sidi Bou Saïd'})
        self.fields['tags_input'].widget.attrs.update({'placeholder': 'famille, gratitude', 'class': 'input'})
        if self.instance.pk:
            self.fields['tags_input'].initial = ', '.join(self.instance.tag_list)
        self._previous_files = {
            'photo': self.instance.photo.name if self.instance.pk else '',
            'audio': self.instance.audio.name if self.instance.pk else '',
        }
        if not (self.instance.pk and self.instance.photo):
            del self.fields['remove_photo']
        if not (self.instance.pk and self.instance.audio):
            del self.fields['remove_audio']
        if not (self.instance.pk and self.instance.est_verrouillee):
            del self.fields['clear_pin']

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if not title:
            from django.utils import timezone
            return f"Note vocale du {timezone.localdate().strftime('%d/%m/%Y')}"
        return title

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo and hasattr(photo, 'size') and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(f'La photo dépasse {MAX_PHOTO_MB} Mo.')
        return photo

    def clean_audio(self):
        audio = self.cleaned_data.get('audio')
        if audio and hasattr(audio, 'size') and audio.size > MAX_AUDIO_MB * 1024 * 1024:
            raise forms.ValidationError(f'La note vocale dépasse {MAX_AUDIO_MB} Mo.')
        return audio

    def clean_pin(self):
        pin = (self.cleaned_data.get('pin') or '').strip()
        if pin and not pin.isdigit():
            raise forms.ValidationError('Le PIN ne doit contenir que des chiffres.')
        return pin

    def clean(self):
        cleaned = super().clean()
        has_text = bool((cleaned.get('content') or '').strip())
        keeps_audio = bool(cleaned.get('audio')) and not cleaned.get('remove_audio')
        if not has_text and not keeps_audio:
            raise forms.ValidationError('Ajoutez un texte ou une note vocale pour enregistrer cette entrée.')
        return cleaned

    def save(self, commit=True):
        entry = super().save(commit=False)
        storage = EntreeJournal._meta.get_field('photo').storage
        for name in ('photo', 'audio'):
            previous = self._previous_files[name]
            if self.cleaned_data.get(f'remove_{name}'):
                if previous:
                    storage.delete(previous)
                setattr(entry, name, '')
            elif name in self.changed_data:
                if previous:
                    storage.delete(previous)

        pin = self.cleaned_data.get('pin')
        if self.cleaned_data.get('clear_pin'):
            entry.set_pin('')
        elif pin:
            entry.set_pin(pin)

        tags_raw = self.cleaned_data.get('tags_input') or ''
        self._pending_tag_names = [part.strip() for part in tags_raw.split(',')]
        entry.tags_legacy = ', '.join(
            n.strip().lstrip('#').lower() for n in self._pending_tag_names if n.strip()
        )

        if commit:
            entry.save()
            self._apply_tags(entry)
        return entry

    def _apply_tags(self, entry):
        if entry.pk and entry.author_id:
            entry.sync_tags_from_names(getattr(self, '_pending_tag_names', []))


class UnlockEntryForm(StyledFormMixin, forms.Form):
    pin = forms.CharField(
        label='Code PIN',
        max_length=6,
        min_length=4,
        widget=forms.PasswordInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code'}),
    )


class ReminderForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Reminder
        fields = ('title', 'remind_at', 'note')
        widgets = {
            'remind_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'note': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['remind_at'].input_formats = ['%Y-%m-%dT%H:%M']
        self.fields['title'].widget.attrs.update({'placeholder': 'ex. Écrire sur ma journée'})
        self.fields['note'].widget.attrs.update({'placeholder': 'Une précision (facultatif)'})


class RappelQuotidienForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Rappel
        fields = ('heure', 'actif')
        widgets = {'heure': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M')}
        help_texts = {
            'heure': 'Heure à laquelle EspritHub vous relance chaque jour pour écrire.',
            'actif': 'Décochez pour suspendre les rappels quotidiens.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['heure'].input_formats = ['%H:%M', '%H:%M:%S']


class ResumeEditForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Resume
        fields = ('contenu',)
        widgets = {
            'contenu': forms.Textarea(
                attrs={
                    'rows': 14,
                    'placeholder': 'Éditez le récit de votre période…',
                }
            ),
        }
        labels = {'contenu': 'Contenu du résumé'}
        help_texts = {
            'contenu': 'Modifiez librement. Une régénération écrasera ce texte.',
        }


class PersonneForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Personne
        fields = ('nom', 'relation', 'notes', 'photo')
        widgets = {
            'notes': forms.Textarea(attrs={'rows': 3}),
            'photo': forms.FileInput(attrs={'accept': 'image/*'}),
        }
        help_texts = {
            'photo': 'Avatar — JPG, PNG ou WebP.',
            'relation': 'Lien avec cette personne (famille, ami, proche…).',
        }

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo and hasattr(photo, 'size') and photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError('La photo dépasse 5 Mo.')
        return photo


class PersonneFusionForm(StyledFormMixin, forms.Form):
    """Fusion de deux personnes (bonus)."""
    cible = forms.ModelChoiceField(
        label='Fusionner avec',
        queryset=Personne.objects.none(),
        help_text='La personne sélectionnée absorbe tous les visages de la personne courante.',
    )

    def __init__(self, user, exclude_pk, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cible'].queryset = Personne.objects.filter(author=user).exclude(pk=exclude_pk)


class AlbumForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Album
        fields = ('titre', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class PhotoUploadForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Photo
        fields = ('titre', 'image', 'album')
        help_texts = {
            'image': 'JPG, PNG, WEBP ou GIF — 10 Mo max. Compression automatique.',
        }

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['album'].queryset = Album.objects.filter(author=user)
        self.fields['album'].required = False
        self.fields['titre'].required = False


class PhotoAlbumForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Photo
        fields = ('album', 'titre')

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['album'].queryset = Album.objects.filter(author=user)
        self.fields['album'].required = False


class VisageManuelForm(StyledFormMixin, forms.Form):
    personne = forms.ModelChoiceField(label='Personne', queryset=Personne.objects.none(), required=False)
    x = forms.FloatField(label='X %', min_value=0, max_value=100, initial=20)
    y = forms.FloatField(label='Y %', min_value=0, max_value=100, initial=20)
    largeur = forms.FloatField(label='Largeur %', min_value=1, max_value=100, initial=25)
    hauteur = forms.FloatField(label='Hauteur %', min_value=1, max_value=100, initial=35)

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['personne'].queryset = Personne.objects.filter(author=user)


class VisageAssignForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = VisageDetecte
        fields = ('personne',)

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['personne'].queryset = Personne.objects.filter(author=user)
        self.fields['personne'].required = False
