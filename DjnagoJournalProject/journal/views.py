"""Vues journal minimales — base commune pour la gestion utilisateurs."""

from django.shortcuts import render

from .decorators import member_required


def home(request):
    return render(request, 'public/home.html')


@member_required
def dashboard(request):
    return render(request, 'front/dashboard_stub.html')
