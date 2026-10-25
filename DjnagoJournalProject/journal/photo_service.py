"""Module 5 — Photos & personnes SANS IA (face_recognition / OpenCV non branchés).

Fonctions prêtes à être remplacées plus tard par une vraie détection de visages.
"""

from __future__ import annotations

from .models import Photo, VisageDetecte
from .services import NotificationService


def sync_photos_from_entries(user) -> int:
    """Indexe les photos déjà présentes sur les entrées du journal."""
    from .models import EntreeJournal

    created = 0
    entries = EntreeJournal.objects.filter(author=user).exclude(photo='')
    for entry in entries:
        photo, was_created = Photo.objects.get_or_create(
            author=user,
            entree=entry,
            defaults={
                'titre': entry.title,
                'source': 'entree',
                'statut_detection': Photo.StatutDetection.EN_ATTENTE,
            },
        )
        if was_created:
            created += 1
        elif not photo.titre:
            photo.titre = entry.title
            photo.save(update_fields=['titre', 'updated_at'])
    return created


def detect_faces(photo: Photo, *, notify: bool = True) -> list[VisageDetecte]:
    """
    Stub local : marque la détection comme terminée sans créer de visage auto.
    Plus tard : OpenCV / face_recognition → créer des VisageDetecte avec boîtes.
    """
    photo.statut_detection = Photo.StatutDetection.EN_COURS
    photo.erreur_detection = ''
    photo.source = 'local'
    photo.save(update_fields=['statut_detection', 'erreur_detection', 'source', 'updated_at'])

    try:
        # Pas d’IA : on ne génère aucun visage automatique.
        # Les visages existants (manuels) sont conservés.
        auto_qs = photo.visages.filter(est_manuel=False)
        auto_qs.delete()

        photo.statut_detection = Photo.StatutDetection.TERMINEE
        photo.erreur_detection = ''
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])

        if notify:
            NotificationService.envoyer(
                photo.author,
                'photo',
                f'Détection terminée pour « {photo.titre or "photo"} » '
                f'(mode local sans IA — ajoutez les personnes à la main).',
            )
    except Exception as exc:
        photo.statut_detection = Photo.StatutDetection.ERREUR
        photo.erreur_detection = str(exc)[:500]
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])
        if notify:
            NotificationService.envoyer(
                photo.author,
                'photo',
                f'Erreur détection « {photo.titre or "photo"} » : {str(exc)[:80]}',
            )
        raise

    return list(photo.visages.all())


def add_manual_face(photo: Photo, *, personne=None, x=20.0, y=20.0, largeur=25.0, hauteur=35.0) -> VisageDetecte:
    """Ajoute un visage manuellement (sans détection)."""
    return VisageDetecte.objects.create(
        photo=photo,
        personne=personne,
        x=max(0.0, min(100.0, float(x))),
        y=max(0.0, min(100.0, float(y))),
        largeur=max(1.0, min(100.0, float(largeur))),
        hauteur=max(1.0, min(100.0, float(hauteur))),
        confiance=100.0,
        est_manuel=True,
    )


def assign_personne(visage: VisageDetecte, personne) -> VisageDetecte:
    visage.personne = personne
    visage.save(update_fields=['personne', 'updated_at'])
    return visage
