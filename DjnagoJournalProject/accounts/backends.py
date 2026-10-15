from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class UsernameOrEmailBackend(ModelBackend):
    """Authenticate with either the username or the e-mail address."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and '@' in username:
            User = get_user_model()
            matches = User.objects.filter(email__iexact=username)
            if matches.count() == 1:
                username = matches.first().get_username()
        return super().authenticate(request, username=username, password=password, **kwargs)
