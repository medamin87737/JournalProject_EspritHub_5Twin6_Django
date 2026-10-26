from django.urls import path

from . import views

app_name = 'journal'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
]
