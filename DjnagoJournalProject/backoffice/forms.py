from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm

from accounts.forms import StyledFormMixin

User = get_user_model()

USER_FIELDS = ('username', 'first_name', 'last_name', 'email', 'role', 'is_active')
USER_LABELS = {
    'username': "Nom d'utilisateur",
    'first_name': 'Prénom',
    'last_name': 'Nom',
    'email': 'Adresse e-mail',
    'role': 'Rôle',
    'is_active': 'Compte actif',
}
USER_HELP = {
    'username': '',
    'role': "Un administrateur accède à l'espace de gestion. Un utilisateur n'accède qu'à son journal.",
    'is_active': 'Décochez pour bloquer la connexion sans supprimer le compte.',
}


class UniqueEmailMixin:
    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Un autre compte utilise déjà cette adresse e-mail.')
        return email


class AdminUserForm(UniqueEmailMixin, StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = USER_FIELDS
        labels = USER_LABELS
        help_texts = USER_HELP
        widgets = {'role': forms.RadioSelect}

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if self.instance.is_superuser:
            self.fields['role'].disabled = True
            self.fields['role'].help_text = 'Un super-administrateur reste toujours administrateur.'

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk == self.actor.pk:
            if cleaned.get('role') != User.Role.ADMIN:
                self.add_error('role', 'Vous ne pouvez pas retirer votre propre rôle d’administrateur.')
            if not cleaned.get('is_active', True):
                self.add_error('is_active', 'Vous ne pouvez pas désactiver votre propre compte.')
        return cleaned


class AdminUserCreateForm(UniqueEmailMixin, StyledFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = USER_FIELDS
        labels = USER_LABELS
        help_texts = USER_HELP
        widgets = {'role': forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['is_active'].initial = True
        self.fields['role'].initial = User.Role.USER


class AdminSetPasswordForm(StyledFormMixin, SetPasswordForm):
    pass
