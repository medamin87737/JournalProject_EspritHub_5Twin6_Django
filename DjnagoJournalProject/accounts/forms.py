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
        self.fields['username'].help_text = 'Lettres, chiffres et @ . + - _'
        self.fields['password1'].label = 'Mot de passe'
        self.fields['password1'].help_text = ''
        self.fields['password2'].label = 'Confirmer le mot de passe'
        self.fields['password2'].help_text = ''
        self.fields['first_name'].widget.attrs.update({'autocomplete': 'given-name', 'placeholder': 'Maya'})
        self.fields['username'].widget.attrs.update({'placeholder': 'maya', 'autocomplete': 'username'})
        self.fields['email'].widget.attrs.update({'autocomplete': 'email', 'placeholder': 'maya@email.com'})
        self.fields['password1'].widget.attrs.update({'autocomplete': 'new-password', 'placeholder': '••••••••'})
        self.fields['password2'].widget.attrs.update({'autocomplete': 'new-password', 'placeholder': '••••••••'})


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_email = (self.instance.email or '').lower() if self.instance.pk else ''

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Un autre compte utilise déjà cette adresse e-mail.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        if (user.email or '').lower() != self._original_email:
            user.email_verified = False
        if commit:
            user.save()
        return user


class ProfilePhotoForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('photo',)
        labels = {'photo': 'Photo de profil'}
        help_texts = {'photo': 'JPG, PNG ou WebP — 5 Mo max.'}

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if not photo:
            return photo
        if getattr(photo, 'size', 0) > 5 * 1024 * 1024:
            raise forms.ValidationError('La photo ne doit pas dépasser 5 Mo.')
        content_type = getattr(photo, 'content_type', '') or ''
        if content_type and content_type not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
            raise forms.ValidationError('Formats acceptés : JPG, PNG, WebP.')
        return photo


class OTPForm(StyledFormMixin, forms.Form):
    code = forms.CharField(
        label='Code à 6 chiffres',
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={
                'inputmode': 'numeric',
                'autocomplete': 'one-time-code',
                'pattern': '[0-9]{6}',
                'placeholder': '000000',
                'aria-describedby': 'otp-help',
            }
        ),
    )

    def clean_code(self):
        code = ''.join(c for c in self.cleaned_data['code'] if c.isdigit())
        if len(code) != 6:
            raise forms.ValidationError('Saisissez le code à 6 chiffres de votre application.')
        return code


class ConfirmPasswordForm(StyledFormMixin, forms.Form):
    password = forms.CharField(
        label='Mot de passe actuel',
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password', 'placeholder': '••••••••'}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data['password']
        if not self.user.check_password(password):
            raise forms.ValidationError('Mot de passe incorrect.')
        return password


class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass


class StyledPasswordResetForm(StyledFormMixin, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].label = 'Adresse e-mail du compte'
        self.fields['email'].widget.attrs.update({
            'placeholder': 'ex. maya@email.com',
            'autocomplete': 'email',
        })

    def get_users(self, email):
        """Compatible MongoDB : recherche e-mail insensible à la casse."""
        email = (email or '').strip()
        if not email:
            return
        try:
            candidates = list(User.objects.filter(email__iexact=email, is_active=True))
        except Exception:
            candidates = []
        if not candidates:
            needle = email.lower()
            candidates = [
                u for u in User.objects.filter(is_active=True)
                if (u.email or '').lower() == needle
            ]
        for user in candidates:
            if user.has_usable_password():
                yield user

    def send_mail(
        self,
        subject_template_name,
        email_template_name,
        context,
        from_email,
        to_email,
        html_email_template_name=None,
    ):
        from django.core.mail import EmailMultiAlternatives
        from django.template import loader
        from django.urls import reverse

        subject = loader.render_to_string(subject_template_name, context)
        subject = "".join(subject.splitlines())
        body = loader.render_to_string(email_template_name, context)

        email_message = EmailMultiAlternatives(subject, body, from_email, [to_email])
        if html_email_template_name is not None:
            html_email = loader.render_to_string(html_email_template_name, context)
            email_message.attach_alternative(html_email, "text/html")

        self._reset_url = f"{context['protocol']}://{context['domain']}" + reverse(
            'password_reset_confirm',
            kwargs={'uidb64': context['uid'], 'token': context['token']},
        )
        try:
            email_message.send(fail_silently=False)
            self._mail_sent = True
        except Exception as exc:
            self._mail_sent = False
            self._mail_error = str(exc)




class StyledSetPasswordForm(StyledFormMixin, SetPasswordForm):
    pass
