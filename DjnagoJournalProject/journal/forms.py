from django import forms

from accounts.forms import StyledFormMixin

from .models import Entry, Reminder

MAX_PHOTO_MB = 10
MAX_AUDIO_MB = 25


class EntryForm(StyledFormMixin, forms.ModelForm):
    remove_photo = forms.BooleanField(label='Retirer la photo actuelle', required=False)
    remove_audio = forms.BooleanField(label='Retirer la note vocale actuelle', required=False)

    class Meta:
        model = Entry
        fields = ('title', 'entry_date', 'mood', 'content', 'location', 'tags', 'photo', 'audio')
        widgets = {
            'entry_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'mood': forms.RadioSelect,
            'content': forms.Textarea(attrs={'rows': 10, 'dir': 'auto'}),
            'photo': forms.FileInput(attrs={'accept': 'image/*'}),
            'audio': forms.FileInput(attrs={'accept': 'audio/*'}),
        }
        help_texts = {
            'tags': 'Séparez les étiquettes par des virgules : famille, voyage, gratitude.',
            'photo': f'JPG, PNG, WEBP ou GIF — {MAX_PHOTO_MB} Mo maximum.',
            'audio': f'Enregistrez directement ou importez un fichier audio — {MAX_AUDIO_MB} Mo maximum.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['mood'].required = False
        self.fields['mood'].choices = [c for c in self.fields['mood'].choices if c[0]] + [('', 'Non précisée')]
        self.fields['title'].widget.attrs.update({'placeholder': 'Donnez un titre à ce moment…'})
        self.fields['content'].widget.attrs.update({'placeholder': 'Écrivez librement ici…'})
        self.fields['location'].widget.attrs.update({'placeholder': 'ex. Sidi Bou Saïd'})
        self.fields['tags'].widget.attrs.update({'placeholder': 'famille, gratitude'})
        self._previous_files = {'photo': self.instance.photo.name, 'audio': self.instance.audio.name}
        if not (self.instance.pk and self.instance.photo):
            del self.fields['remove_photo']
        if not (self.instance.pk and self.instance.audio):
            del self.fields['remove_audio']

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

    def clean(self):
        cleaned = super().clean()
        has_text = bool((cleaned.get('content') or '').strip())
        keeps_audio = bool(cleaned.get('audio')) and not cleaned.get('remove_audio')
        if not has_text and not keeps_audio:
            raise forms.ValidationError('Ajoutez un texte ou une note vocale pour enregistrer cette entrée.')
        return cleaned

    def save(self, commit=True):
        entry = super().save(commit=False)
        storage = Entry._meta.get_field('photo').storage
        for name in ('photo', 'audio'):
            previous = self._previous_files[name]
            if name in self.changed_data:
                if previous:
                    storage.delete(previous)
            elif self.cleaned_data.get(f'remove_{name}'):
                if previous:
                    storage.delete(previous)
                setattr(entry, name, '')
        if commit:
            entry.save()
        return entry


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
