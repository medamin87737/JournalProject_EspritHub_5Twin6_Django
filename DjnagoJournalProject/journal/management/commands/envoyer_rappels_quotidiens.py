"""
Cron / Task Scheduler : envoie une notification aux utilisateurs dont le rappel
quotidien est actif et dont l’heure est atteinte aujourd’hui.

Exemple Windows (toutes les 5 minutes) :
  ...\\EspritHub\\Scripts\\python.exe manage.py envoyer_rappels_quotidiens
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from journal.models import Rappel
from journal.services import NotificationService


class Command(BaseCommand):
    help = 'Envoie les notifications de rappel quotidien dues à l’heure actuelle.'

    def handle(self, *args, **options):
        now = timezone.localtime()
        today = now.date()
        current_time = now.time().replace(second=0, microsecond=0)
        sent = 0
        for rappel in Rappel.objects.filter(actif=True).select_related('owner'):
            if rappel.last_sent_on == today:
                continue
            if rappel.heure.replace(second=0, microsecond=0) > current_time:
                continue
            NotificationService.envoyer(
                rappel.owner,
                'rappel',
                f'Il est {rappel.heure:%H:%M} — prenez un moment pour écrire dans votre journal.',
            )
            rappel.last_sent_on = today
            rappel.save(update_fields=['last_sent_on'])
            sent += 1
        self.stdout.write(self.style.SUCCESS(f'{sent} rappel(s) quotidien(s) envoyé(s).'))
