from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy

from journal.models import Entry, Reminder

from .forms import (
    LoginForm,
    ProfileForm,
    SignUpForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
)


class LoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        if self.request.user.is_admin:
            return reverse('backoffice:dashboard')
        return super().get_default_redirect_url()


def signup(request):
    if request.user.is_authenticated:
        return redirect('backoffice:dashboard' if request.user.is_admin else 'journal:dashboard')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='accounts.backends.UsernameOrEmailBackend')
        messages.success(request, f'Bienvenue {user.first_name} ! Votre journal privé est prêt.')
        return redirect('journal:dashboard')
    return render(request, 'accounts/signup.html', {'form': form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Vos informations ont été mises à jour.')
        return redirect('profile')
    if request.user.is_admin:
        return render(request, 'backoffice/profile.html', {'form': form})
    stats = {
        'entries': Entry.objects.filter(author=request.user).count(),
        'voice_notes': Entry.objects.filter(author=request.user).exclude(audio='').count(),
        'reminders': Reminder.objects.filter(owner=request.user, done=False).count(),
    }
    return render(request, 'accounts/profile.html', {'form': form, 'stats': stats})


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
    subject_template_name = 'accounts/emails/password_reset_subject.txt'


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    form_class = StyledSetPasswordForm


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
