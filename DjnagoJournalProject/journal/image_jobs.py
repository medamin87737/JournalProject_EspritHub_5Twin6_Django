"""Pipeline async Module 4 — génération d’illustrations."""

from __future__ import annotations

import logging
import threading

from django.db import close_old_connections

from . import image_ai
from .ai import AIUnavailable
from .models import ImageGeneree
from .services import NotificationService

logger = logging.getLogger(__name__)


def queue_illustration(illustration_id):
    def runner():
        close_old_connections()
        try:
            process_illustration(illustration_id)
        except Exception:
            logger.exception('Illustration %s a échoué', illustration_id)
        finally:
            close_old_connections()

    threading.Thread(target=runner, name=f'illu-{illustration_id}', daemon=True).start()


def process_illustration(illustration_id):
    try:
        illu = ImageGeneree.objects.select_related('entree', 'entree__author').get(pk=illustration_id)
    except ImageGeneree.DoesNotExist:
        return

    illu.statut = ImageGeneree.Statut.EN_COURS
    illu.erreur = ''
    illu.save(update_fields=['statut', 'erreur', 'updated_at'])

    try:
        raw, source = image_ai.generate_image_bytes(illu.prompt)
        # Désactiver les autres principales
        ImageGeneree.objects.filter(entree=illu.entree, est_principale=True).exclude(pk=illu.pk).update(
            est_principale=False
        )
        illu.est_principale = True
        image_ai.save_image_to_model(illu, raw, source)
        NotificationService.envoyer(
            illu.entree.author,
            'illustration',
            f'Illustration IA prête pour « {illu.entree.title} » ({illu.get_style_display()}).',
        )
    except AIUnavailable as exc:
        illu.statut = ImageGeneree.Statut.ERREUR
        illu.erreur = str(exc)[:500]
        illu.save(update_fields=['statut', 'erreur', 'updated_at'])
        NotificationService.envoyer(
            illu.entree.author,
            'illustration',
            f'Illustration en erreur pour « {illu.entree.title} » : {str(exc)[:100]}',
        )
    except Exception as exc:
        logger.exception('Erreur illustration')
        illu.statut = ImageGeneree.Statut.ERREUR
        illu.erreur = f'Erreur interne : {exc}'[:500]
        illu.save(update_fields=['statut', 'erreur', 'updated_at'])
