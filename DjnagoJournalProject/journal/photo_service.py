"""Module 5 — Photos & personnes avec détection de visages via OpenCV.

Détection  : Haar Cascade (frontalface) inclus dans opencv-python-headless.
Encodage   : histogramme de couleurs 3×16 bins (128 floats) — sans face_recognition.
Regroupement : distance euclidienne entre encodages → suggestion du plus proche.
Compression : Pillow redimensionne les images > MAX_DIM à l'upload.
"""

from __future__ import annotations

import io
import logging
import math
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

# Dimensions max à l'upload (compression Pillow)
MAX_DIM = 1920
# Seuil de distance pour considérer deux visages comme la même personne
MATCH_THRESHOLD = 0.45
# Confiance minimale pour garder un visage OpenCV
MIN_CONFIDENCE = 0.0  # Haar n'a pas de score ; on garde tout


# ---------------------------------------------------------------------------
# Helpers image
# ---------------------------------------------------------------------------

def _compress_image(data: bytes, max_dim: int = MAX_DIM) -> bytes:
    """Redimensionne et compresse en JPEG si l'image dépasse max_dim."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        img = img.convert('RGB')
        w, h = img.size
        if max(w, h) > max_dim:
            ratio = max_dim / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=85, optimize=True)
        return buf.getvalue()
    except Exception as exc:
        logger.warning('Compression image échouée : %s', exc)
        return data


def _require_cv():
    """Importe OpenCV / numpy, avec un message clair si pip install est incomplet."""
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV n'est pas installé. Relancez : pip install -r requirements.txt"
        ) from exc
    return cv2, np


def _open_image_cv(file_field):
    """Ouvre un FileField Django en tableau numpy pour OpenCV."""
    cv2, np = _require_cv()

    try:
        file_field.open('rb')
        data = file_field.read()
        file_field.close()
    except Exception:
        return None
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img


# ---------------------------------------------------------------------------
# Encodage de visage (histogramme couleur)
# ---------------------------------------------------------------------------

def _encode_face_region(img_bgr, x: int, y: int, w: int, h: int) -> list[float]:
    """
    Retourne un vecteur de 128 floats représentant la région du visage.
    Utilise un histogramme HSV 3 canaux × 16 bins normalisé.
    """
    cv2, np = _require_cv()

    roi = img_bgr[y:y + h, x:x + w]
    if roi.size == 0:
        return []
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    enc: list[float] = []
    for ch, bins in enumerate([16, 8, 8]):  # H, S, V — total 32 bins
        hist = cv2.calcHist([hsv], [ch], None, [bins], [0, 256])
        cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
        enc.extend(float(v[0]) for v in hist)
    # Compléter à 128 en ajoutant des zéros
    enc.extend([0.0] * (128 - len(enc)))
    return enc[:128]


def _euclidean(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# ---------------------------------------------------------------------------
# Détection OpenCV
# ---------------------------------------------------------------------------

def _detect_faces_cv(img_bgr) -> list[dict]:
    """
    Lance le Haar Cascade sur l'image.
    Retourne une liste de dicts {x, y, w, h} en pixels absolus.
    """
    cv2, _np = _require_cv()

    cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    cascade = cv2.CascadeClassifier(cascade_path)
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30),
    )
    result = []
    if len(faces):
        for (x, y, w, h) in faces:
            result.append({'x': int(x), 'y': int(y), 'w': int(w), 'h': int(h)})
    return result


# ---------------------------------------------------------------------------
# Regroupement & suggestion
# ---------------------------------------------------------------------------

def suggest_personne(encoding: list[float], author, exclude_pk=None):
    """
    Retourne la Personne connue la plus proche de l'encodage donné,
    ou None si aucune n'est assez proche.
    """
    from .models import Personne

    best_dist = MATCH_THRESHOLD
    best_p = None
    for p in Personne.objects.filter(author=author).exclude(encoding_ref=[]):
        if exclude_pk and str(p.pk) == str(exclude_pk):
            continue
        d = _euclidean(encoding, p.encoding_ref)
        if d < best_dist:
            best_dist = d
            best_p = p
    return best_p


def update_personne_encoding(personne) -> None:
    """Met à jour encoding_ref avec la moyenne de tous les encodages de ses visages."""
    from .models import VisageDetecte

    visages = list(VisageDetecte.objects.filter(personne=personne).exclude(encoding=[]))
    if not visages:
        return
    n = len(visages)
    length = len(visages[0].encoding)
    avg = [sum(v.encoding[i] for v in visages) / n for i in range(length)]
    personne.encoding_ref = avg
    personne.save(update_fields=['encoding_ref', 'updated_at'])


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------

def compress_and_save(upload_file) -> bytes:
    """Lit, compresse et retourne les bytes d'un fichier uploadé."""
    data = upload_file.read()
    return _compress_image(data)


def sync_photos_from_entries(user) -> int:
    """Indexe les photos déjà présentes sur les entrées du journal."""
    from .models import EntreeJournal, Photo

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


def detect_faces(photo, *, notify: bool = True) -> list:
    """
    Détecte les visages avec OpenCV Haar Cascade.
    Crée des VisageDetecte avec coordonnées % et encodage couleur.
    Suggère automatiquement la personne la plus proche.
    """
    from .models import Photo, VisageDetecte
    from .services import NotificationService

    photo.statut_detection = Photo.StatutDetection.EN_COURS
    photo.erreur_detection = ''
    photo.source = 'opencv'
    photo.save(update_fields=['statut_detection', 'erreur_detection', 'source', 'updated_at'])

    try:
        # Résoudre le fichier image (Photo uploadée ou liée à une entrée)
        field = photo.resolve_file()
        if not field:
            raise ValueError('Aucun fichier image trouvé.')

        img = _open_image_cv(field)
        if img is None:
            raise ValueError('Impossible de décoder l\'image.')

        h_img, w_img = img.shape[:2]
        if h_img == 0 or w_img == 0:
            raise ValueError('Image vide.')

        # Supprimer les anciens visages auto (conserver les manuels)
        photo.visages.filter(est_manuel=False).delete()

        raw_faces = _detect_faces_cv(img)
        created_visages = []
        new_persons: list[str] = []

        for face in raw_faces:
            x_px, y_px, w_px, h_px = face['x'], face['y'], face['w'], face['h']
            # Convertir en pourcentages
            x_pct = round(x_px / w_img * 100, 2)
            y_pct = round(y_px / h_img * 100, 2)
            w_pct = round(w_px / w_img * 100, 2)
            h_pct = round(h_px / h_img * 100, 2)

            encoding = _encode_face_region(img, x_px, y_px, w_px, h_px)

            # Suggestion de personne
            suggestion = suggest_personne(encoding, photo.author) if encoding else None

            v = VisageDetecte.objects.create(
                photo=photo,
                personne=suggestion,
                x=x_pct,
                y=y_pct,
                largeur=w_pct,
                hauteur=h_pct,
                confiance=85.0,
                encoding=encoding,
                est_manuel=False,
            )
            created_visages.append(v)

            if suggestion is None and encoding:
                new_persons.append(f'visage {len(created_visages)}')

        photo.statut_detection = Photo.StatutDetection.TERMINEE
        photo.erreur_detection = ''
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])

        n = len(raw_faces)
        if notify:
            if new_persons:
                NotificationService.envoyer(
                    photo.author,
                    'photo',
                    f'{n} visage(s) détecté(s) dans « {photo.titre or "photo"} ». '
                    f'{len(new_persons)} nouvelle(s) personne(s) — voulez-vous les nommer ?',
                )
            else:
                NotificationService.envoyer(
                    photo.author,
                    'photo',
                    f'{n} visage(s) détecté(s) dans « {photo.titre or "photo"} »'
                    + (f' — {sum(1 for v in created_visages if v.personne)} reconnue(s).' if n else '.'),
                )

    except Exception as exc:
        logger.exception('Erreur détection visages photo %s', photo.pk)
        photo.statut_detection = Photo.StatutDetection.ERREUR
        photo.erreur_detection = str(exc)[:500]
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])
        if notify:
            from .services import NotificationService
            NotificationService.envoyer(
                photo.author,
                'photo',
                f'Erreur détection « {photo.titre or "photo"} » : {str(exc)[:80]}',
            )
        raise

    return list(photo.visages.all())


def add_manual_face(photo, *, personne=None, x=20.0, y=20.0, largeur=25.0, hauteur=35.0):
    """Ajoute un visage manuellement. Met à jour encoding_ref de la personne si fournie."""
    from .models import VisageDetecte

    field = photo.resolve_file()
    encoding = []
    if field:
        img = _open_image_cv(field)
        if img is not None:
            h_img, w_img = img.shape[:2]
            x_px = int(x / 100 * w_img)
            y_px = int(y / 100 * h_img)
            w_px = int(largeur / 100 * w_img)
            h_px = int(hauteur / 100 * h_img)
            encoding = _encode_face_region(img, x_px, y_px, w_px, h_px)

    v = VisageDetecte.objects.create(
        photo=photo,
        personne=personne,
        x=max(0.0, min(100.0, float(x))),
        y=max(0.0, min(100.0, float(y))),
        largeur=max(1.0, min(100.0, float(largeur))),
        hauteur=max(1.0, min(100.0, float(hauteur))),
        confiance=100.0,
        encoding=encoding,
        est_manuel=True,
    )
    if personne and encoding:
        update_personne_encoding(personne)
    return v


def assign_personne(visage, personne):
    """Assigne (ou retire) une personne à un visage et met à jour son encoding_ref."""
    old_personne = visage.personne
    visage.personne = personne
    visage.save(update_fields=['personne', 'updated_at'])
    if personne:
        update_personne_encoding(personne)
    if old_personne and old_personne != personne:
        update_personne_encoding(old_personne)
    return visage


def merge_personnes(personne_source, personne_cible) -> None:
    """
    Fusionne personne_source dans personne_cible :
    - réassigne tous ses visages
    - met à jour l'encoding_ref de la cible
    - supprime la source
    """
    from .models import VisageDetecte

    VisageDetecte.objects.filter(personne=personne_source).update(personne=personne_cible)
    update_personne_encoding(personne_cible)
    personne_source.delete()


def delete_biometric_data(personne) -> None:
    """Supprime toutes les données biométriques (encodages) d'une personne (RGPD)."""
    from .models import VisageDetecte

    VisageDetecte.objects.filter(personne=personne).update(encoding=[])
    personne.encoding_ref = []
    personne.save(update_fields=['encoding_ref', 'updated_at'])
