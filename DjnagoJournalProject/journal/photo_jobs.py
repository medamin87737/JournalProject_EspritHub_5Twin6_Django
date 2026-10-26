"""Détection de visages en arrière-plan (Module 5)."""

from __future__ import annotations

import logging
import threading

from django.db import close_old_connections

logger = logging.getLogger(__name__)


def queue_face_detection(photo_id, *, notify: bool = True):
    def runner():
        close_old_connections()
        try:
            from . import photo_service

            photo_service.run_detection_job(photo_id, notify=notify)
        except Exception:
            logger.exception('Détection visages photo %s a échoué', photo_id)
        finally:
            close_old_connections()

    thread = threading.Thread(target=runner, name=f'photo-faces-{photo_id}', daemon=True)
    thread.start()
    return thread
