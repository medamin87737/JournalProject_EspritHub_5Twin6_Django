from django.apps import AppConfig


class JournalConfig(AppConfig):
    default_auto_field = 'django_mongodb_backend.fields.ObjectIdAutoField'
    name = 'journal'
    verbose_name = 'Journal'
