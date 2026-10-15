from django.contrib import admin
from django.urls import include, path, register_converter

from journal import views as journal_views

from .converters import ObjectIdConverter

register_converter(ObjectIdConverter, 'oid')

urlpatterns = [
    path('', journal_views.home, name='home'),
    path('compte/', include('accounts.urls')),
    path('espace/', include('journal.urls')),
    path('gestion/', include('backoffice.urls')),
    path('admin/', admin.site.urls),
]
