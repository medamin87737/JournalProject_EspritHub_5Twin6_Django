from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from journal.models import Entry, Reminder
from journal.safe_storage import sniff_content_type

from .forms import (
    ConfirmPasswordForm,
    LoginForm,
    OTPForm,
    ProfileForm,
    ProfilePhotoForm,
    SignUpForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
)
from . import security as sec

User = get_user_model()
PENDING_2FA_KEY = 'pending_2fa_user_id'
PENDING_TOTP_SECRET = 'pending_totp_secret'


def _profile_template(user):
    return 'backoffice/profile.html' if user.is_admin else 'accounts/profile.html'


def _shell_template(user, name):
    """Front ou back-office selon le rôle (évite {% extends %} conditionnel)."""
    if user.is_admin:
        return f'accounts/{name}_bo.html'
    return f'accounts/{name}.html'


def _login_destination(user):
    if user.is_admin:
        return reverse('backoffice:dashboard')
    return reverse('journal:dashboard')


class LoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if user.totp_enabled and user.totp_secret:
            self.request.session[PENDING_2FA_KEY] = str(user.pk)
            self.request.session['pending_2fa_backend'] = user.backend
            return redirect('login_2fa')
        login(self.request, user)
        messages.success(self.request, f'Bon retour, {user.first_name or user.username} !')
        return redirect(self.get_success_url())

    def get_default_redirect_url(self):
        if self.request.user.is_authenticated and self.request.user.is_admin:
            return reverse('backoffice:dashboard')
        return super().get_default_redirect_url()


@require_http_methods(['GET', 'POST'])
def login_2fa(request):
    uid = request.session.get(PENDING_2FA_KEY)
    if not uid:
        return redirect('login')
    try:
        user = User.objects.get(pk=uid, is_active=True)
    except User.DoesNotExist:
        request.session.pop(PENDING_2FA_KEY, None)
        messages.error(request, 'Session expirée. Reconnectez-vous.')
        return redirect('login')

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if sec.verify_totp(user.totp_secret, form.cleaned_data['code']):
            backend = request.session.pop('pending_2fa_backend', None) or 'accounts.backends.UsernameOrEmailBackend'
            request.session.pop(PENDING_2FA_KEY, None)
            login(request, user, backend=backend)
            messages.success(request, 'Double authentification réussie.')
            return redirect(_login_destination(user))
        form.add_error('code', 'Code incorrect ou expiré. Réessayez.')

    return render(request, 'accounts/login_2fa.html', {'form': form, 'user_hint': user.email})


def signup(request):
    if request.user.is_authenticated:
        return redirect('backoffice:dashboard' if request.user.is_admin else 'journal:dashboard')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='accounts.backends.UsernameOrEmailBackend')
        try:
            sec.send_verification_email(request, user)
            messages.success(
                request,
                f'Bienvenue {user.first_name} ! Un e-mail de vérification a été envoyé à {user.email}.',
            )
        except Exception:
            messages.success(
                request,
                f'Bienvenue {user.first_name} ! Votre journal est prêt. '
                'Vous pourrez vérifier votre e-mail depuis le profil.',
            )
        return redirect('journal:dashboard')
    return render(request, 'accounts/signup.html', {'form': form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    photo_form = ProfilePhotoForm()
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Vos informations ont été mises à jour.')
        return redirect('profile')
    stats = None
    if not request.user.is_admin:
        stats = {
            'entries': Entry.objects.filter(author=request.user).count(),
            'voice_notes': Entry.objects.filter(author=request.user).exclude(audio='').count(),
            'reminders': Reminder.objects.filter(owner=request.user, done=False).count(),
        }
    return render(
        request,
        _profile_template(request.user),
        {
            'form': form,
            'photo_form': photo_form,
            'stats': stats,
        },
    )


@login_required
@require_POST
def profile_photo(request):
    form = ProfilePhotoForm(request.POST, request.FILES, instance=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, 'Photo de profil mise à jour.')
    else:
        for err in form.errors.get('photo', form.errors.get('__all__', [])):
            messages.error(request, err)
        if not form.errors:
            messages.error(request, 'Impossible d’enregistrer la photo.')
    return redirect('profile')


@login_required
@require_POST
def profile_photo_delete(request):
    user = request.user
    if user.photo:
        user.photo.delete(save=False)
        user.photo = None
        user.save(update_fields=['photo'])
        messages.success(request, 'Photo de profil supprimée.')
    return redirect('profile')


@login_required
@require_GET
def profile_photo_media(request):
    user = request.user
    if not user.photo:
        raise Http404
    try:
        fh = user.photo.open('rb')
    except FileNotFoundError as exc:
        raise Http404 from exc
    header = fh.read(64)
    fh.seek(0)
    return FileResponse(fh, content_type=sniff_content_type(user.photo.name, header))


@login_required
@require_POST
def email_verify_send(request):
    from django.conf import settings as dj_settings
    from django.utils.html import format_html

    if request.user.email_verified:
        messages.info(request, 'Votre adresse e-mail est déjà vérifiée.')
        return redirect('profile')
    if 'console' in (dj_settings.EMAIL_BACKEND or ''):
        token = sec.make_email_token(request.user)
        confirm_url = request.build_absolute_uri(reverse('email_verify_confirm', kwargs={'token': token}))
        messages.info(
            request,
            format_html(
                'Mode console actif. <a href="{}" class="btn btn-sm btn-primary" style="margin-left: 8px;">Confirmer l’e-mail</a>',
                confirm_url,
            ),
        )
        return redirect('profile')
    try:
        sec.send_verification_email(request, request.user)
        messages.success(
            request,
            f'E-mail de vérification envoyé à {request.user.email}. '
            'Vérifiez boîte de réception et spam.',
        )
    except Exception as exc:
        token = sec.make_email_token(request.user)
        confirm_url = request.build_absolute_uri(reverse('email_verify_confirm', kwargs={'token': token}))
        messages.warning(
            request,
            format_html(
                "Le serveur d'hébergement bloque le port SMTP sortant. "
                "<a href='{}' class='btn btn-sm btn-primary' style='margin-left: 8px; color: #fff;'>Confirmer mon e-mail maintenant</a>",
                confirm_url,
            ),
        )
    return redirect('profile')


@require_GET
def email_verify_confirm(request, token):
    data = sec.load_email_token(token)
    if not data:
        messages.error(request, 'Lien de vérification invalide ou expiré.')
        return redirect('login' if not request.user.is_authenticated else 'profile')
    try:
        user = User.objects.get(pk=data['uid'])
    except User.DoesNotExist:
        messages.error(request, 'Compte introuvable.')
        return redirect('home')
    if user.email.lower() != str(data.get('email', '')).lower():
        messages.error(request, 'L’adresse e-mail a changé depuis l’envoi du lien. Demandez un nouvel e-mail.')
        return redirect('profile' if request.user.is_authenticated else 'login')
    user.email_verified = True
    user.save(update_fields=['email_verified'])
    messages.success(request, 'Adresse e-mail vérifiée avec succès.')
    if request.user.is_authenticated:
        return redirect('profile')
    return redirect('login')


@login_required
@require_http_methods(['GET', 'POST'])
def totp_setup(request):
    if request.user.totp_enabled:
        messages.info(request, 'La double authentification est déjà activée.')
        return redirect('profile')

    secret = request.session.get(PENDING_TOTP_SECRET)
    if not secret:
        secret = sec.new_totp_secret()
        request.session[PENDING_TOTP_SECRET] = secret

    form = OTPForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if sec.verify_totp(secret, form.cleaned_data['code']):
            user = request.user
            user.totp_secret = secret
            user.totp_enabled = True
            user.save(update_fields=['totp_secret', 'totp_enabled'])
            request.session.pop(PENDING_TOTP_SECRET, None)
            messages.success(request, 'Double authentification activée.')
            return redirect('profile')
        form.add_error('code', 'Code incorrect. Scannez le QR puis saisissez le code actuel.')

    uri = sec.totp_provisioning_uri(request.user, secret)
    return render(
        request,
        _shell_template(request.user, 'totp_setup'),
        {
            'form': form,
            'qr_data_uri': sec.totp_qr_data_uri(uri),
            'secret': secret,
        },
    )


@login_required
@require_http_methods(['GET', 'POST'])
def totp_disable(request):
    if not request.user.totp_enabled:
        return redirect('profile')
    form = ConfirmPasswordForm(request.user, request.POST or None)
    otp_form = OTPForm(request.POST or None) if request.method == 'POST' else OTPForm()
    if request.method == 'POST':
        ok_pwd = form.is_valid()
        ok_otp = otp_form.is_valid() and sec.verify_totp(request.user.totp_secret, otp_form.cleaned_data['code'])
        if ok_pwd and ok_otp:
            user = request.user
            user.totp_enabled = False
            user.totp_secret = ''
            user.save(update_fields=['totp_enabled', 'totp_secret'])
            messages.success(request, 'Double authentification désactivée.')
            return redirect('profile')
        if ok_pwd and not ok_otp:
            otp_form.add_error('code', 'Code 2FA incorrect.')
    return render(
        request,
        _shell_template(request.user, 'totp_disable'),
        {'form': form, 'otp_form': otp_form},
    )


@login_required
@require_http_methods(['GET', 'POST'])
def account_deactivate(request):
    form = ConfirmPasswordForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = request.user
        user.is_active = False
        user.save(update_fields=['is_active'])
        logout(request)
        messages.success(request, 'Votre compte a été désactivé. Un administrateur peut le réactiver.')
        return redirect('home')
    return render(
        request,
        _shell_template(request.user, 'account_deactivate'),
        {'form': form},
    )


@login_required
@require_http_methods(['GET', 'POST'])
def account_delete(request):
    form = ConfirmPasswordForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = request.user
        if user.is_admin and User.objects.filter(role=User.Role.ADMIN, is_active=True).count() <= 1:
            messages.error(request, 'Impossible de supprimer le dernier administrateur actif.')
            return redirect('profile')
        logout(request)
        if user.photo:
            user.photo.delete(save=False)
        user.delete()
        messages.success(request, 'Votre compte a été définitivement supprimé.')
        return redirect('home')
    return render(
        request,
        _shell_template(request.user, 'account_delete'),
        {'form': form},
    )


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = 'accounts/password_change.html'
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy('profile')

    def get_template_names(self):
        if self.request.user.is_admin:
            return ['backoffice/password_change.html']
        return super().get_template_names()

    def form_valid(self, form):
        messages.success(self.request, 'Votre mot de passe a été modifié.')
        return super().form_valid(form)


class PasswordResetView(auth_views.PasswordResetView):
    template_name = 'accounts/password_reset.html'
    form_class = StyledPasswordResetForm
    email_template_name = 'accounts/emails/password_reset_email.txt'
    html_email_template_name = 'accounts/emails/password_reset_email.html'
    subject_template_name = 'accounts/emails/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')

    def get_from_email(self):
        from django.conf import settings as dj_settings

        return getattr(dj_settings, 'DEFAULT_FROM_EMAIL', None) or getattr(
            dj_settings, 'EMAIL_HOST_USER', None
        )

    def form_valid(self, form):
        from django.conf import settings as dj_settings
        from django.utils.html import format_html

        opts = {
            'use_https': self.request.is_secure(),
            'token_generator': self.token_generator,
            'from_email': self.get_from_email(),
            'email_template_name': self.email_template_name,
            'subject_template_name': self.subject_template_name,
            'request': self.request,
            'html_email_template_name': self.html_email_template_name,
            'extra_email_context': self.extra_email_context,
        }
        try:
            form.save(**opts)
        except Exception:
            pass

        mail_sent = getattr(form, '_mail_sent', True)
        reset_url = getattr(form, '_reset_url', None)

        if 'console' in (dj_settings.EMAIL_BACKEND or ''):
            if reset_url:
                messages.info(
                    self.request,
                    format_html(
                        'Mode console actif. <a href="{}" class="btn btn-sm btn-primary" style="margin-left: 8px;">Réinitialiser ici</a>',
                        reset_url,
                    ),
                )
            else:
                messages.warning(
                    self.request,
                    'SMTP inactif (mode console) : l’e-mail apparaît dans le terminal du serveur.',
                )
        elif mail_sent:
            messages.success(
                self.request,
                'Si un compte existe pour cet e-mail, un lien vient d’être envoyé (vérifiez aussi les spams).',
            )
        else:
            if reset_url:
                messages.warning(
                    self.request,
                    format_html(
                        "L'hébergeur Render bloque les e-mails sortants sur son offre gratuite. "
                        "<a href='{}' class='btn btn-sm btn-primary' style='margin-left: 10px; color: #fff; font-weight: bold;'>Réinitialiser mon mot de passe ici</a>",
                        reset_url,
                    ),
                )
            else:
                messages.success(
                    self.request,
                    'Si un compte existe pour cet e-mail, un lien vient d’être envoyé (vérifiez aussi les spams).',
                )
        return redirect(self.get_success_url())



class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy('password_reset_complete')

    def form_valid(self, form):
        messages.success(self.request, 'Mot de passe mis à jour. Vous pouvez vous connecter.')
        return super().form_valid(form)


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
