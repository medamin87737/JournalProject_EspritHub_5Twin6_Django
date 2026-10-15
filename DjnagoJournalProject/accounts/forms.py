from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)

User = get_user_model()


class StyledFormMixin:
    """Adds the design-system CSS classes to every widget of a form."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
                continue
            if isinstance(widget, forms.CheckboxInput):
                css = 'check'
            elif isinstance(widget, forms.Select):
                css = 'input select'
            elif isinstance(widget, forms.Textarea):
                css = 'input textarea'
            elif isinstance(widget, forms.FileInput):
                css = 'file-input'
            else:
                css = 'input'
            widget.attrs['class'] = f"{widget.attrs.get('class', '')} {css}".strip()


class LoginForm(StyledFormMixin, AuthenticationForm):
    error_messages = {
        'invalid_login': "Identifiant ou mot de passe incorrect. Vérifiez vos informations et réessayez.",
        'inactive': "Ce compte est désactivé. Contactez un administrateur.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = "Nom d'utilisateur ou e-mail"
        self.fields['username'].widget.attrs.update(
            {'placeholder': 'ex. maya ou maya@email.com', 'autocomplete': 'username'}
        )
        self.fields['password'].label = 'Mot de passe'
        self.fields['password'].widget.attrs.update(
            {'placeholder': 'Votre mot de passe', 'autocomplete': 'current-password'}
        )


class SignUpForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(label='Prénom', max_length=150)
    email = forms.EmailField(label='Adresse e-mail')

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = "Nom d'utilisateur"
        self.fields['username'].help_text = 'Lettres, chiffres et @/./+/-/_ uniquement.'
        self.fields['first_name'].widget.attrs.update({'autocomplete': 'given-name', 'placeholder': 'Maya'})
        self.fields['username'].widget.attrs.update({'placeholder': 'maya'})
        self.fields['email'].widget.attrs.update({'autocomplete': 'email', 'placeholder': 'maya@email.com'})

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Un compte utilise déjà cette adresse e-mail.')
        return email


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')
        labels = {'first_name': 'Prénom', 'last_name': 'Nom', 'email': 'Adresse e-mail'}

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Un autre compte utilise déjà cette adresse e-mail.')
        return email


class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass


class StyledPasswordResetForm(StyledFormMixin, PasswordResetForm):
    pass


class StyledSetPasswordForm(StyledFormMixin, SetPasswordForm):
    pass
