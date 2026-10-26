from django.contrib import admin
from django.urls import include, path, register_converter
from django.views.generic import TemplateView

from journal import views as journal_views

from .converters import ObjectIdConverter

register_converter(ObjectIdConverter, 'oid')

urlpatterns = [
    path('', journal_views.home, name='home'),
    path('compte/', include('accounts.urls')),
    path('espace/', include('journal.urls')),
    path('gestion/', include('backoffice.urls')),
    path('admin/', admin.site.urls),
    # Aperçu des pages d’erreur (dev / démo)
    path('erreur/400/', TemplateView.as_view(template_name='400.html'), name='error_400'),
    path('erreur/403/', TemplateView.as_view(template_name='403.html'), name='error_403'),
    path('erreur/404/', TemplateView.as_view(template_name='404.html'), name='error_404'),
    path('erreur/500/', TemplateView.as_view(template_name='500.html'), name='error_500'),
]

handler400 = 'django.views.defaults.bad_request'
handler403 = 'django.views.defaults.permission_denied'
handler404 = 'django.views.defaults.page_not_found'
handler500 = 'django.views.defaults.server_error'
