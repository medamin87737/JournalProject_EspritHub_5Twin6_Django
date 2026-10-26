"""Module 5 — Photos & personnes (OpenCV YuNet + SFace).

Détection     : YuNet (OpenCV FaceDetectorYN), Haar frontal strict en repli.
Reconnaissance: SFace (alignCrop + embedding), 1 personne max par visage.
Encodage repli: 8×8 luminance + histogramme HSV.
Compression   : Pillow.
"""

from __future__ import annotations

import io
import logging
import math
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from django.core.files.base import ContentFile
from django.utils import timezone

logger = logging.getLogger(__name__)

MAX_DIM = 1920
THUMB_DIM = 480
# Cosine SFace (OpenCV recommande 0.363). Un peu plus strict pour éviter les homonymes.
MATCH_THRESHOLD = 0.55  # repli euclidien (anciens vecteurs histogramme)
COSINE_THRESHOLD = 0.42
# YuNet est entraîné sur des visages ~10–300 px : on réduit l’image avant inférence.
YUNET_MAX_SIDE = 480
YUNET_SCORE = 0.82
YUNET_NMS = 0.3
_DATA_DIR = Path(__file__).resolve().parent / 'data'
YUNET_MODEL = _DATA_DIR / 'face_detection_yunet_2023mar.onnx'
SFACE_MODEL = _DATA_DIR / 'face_recognition_sface_2021dec.onnx'
SFACE_URLS = (
    'https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx?download=true',
    'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx',
)
_sface_recognizer = None

if TYPE_CHECKING:
    pass


class FaceConsentRequired(PermissionError):
    """L’utilisateur n’a pas consenti à la reconnaissance faciale."""


def _require_cv():
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV n'est pas installé. Relancez : pip install -r requirements.txt"
        ) from exc
    return cv2, np


def _compress_image(data: bytes, max_dim: int = MAX_DIM, quality: int = 85) -> bytes:
    try:
        from PIL import Image, ImageOps

        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img) or img
        img = img.convert('RGB')
        w, h = img.size
        if max(w, h) > max_dim:
            ratio = max_dim / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=quality, optimize=True)
        return buf.getvalue()
    except Exception as exc:
        logger.warning('Compression image échouée : %s', exc)
        return data


def make_thumbnail(data: bytes) -> bytes:
    return _compress_image(data, max_dim=THUMB_DIM, quality=72)


def _open_image_cv(file_field):
    cv2, np = _require_cv()
    try:
        file_field.open('rb')
        data = file_field.read()
        file_field.close()
    except Exception:
        return None
    arr = np.frombuffer(data, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def _l2_normalize(vec: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / n for x in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return -1.0
    return float(sum(x * y for x, y in zip(a, b)))


def _euclidean(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _ensure_sface_model() -> Path | None:
    if SFACE_MODEL.exists() and SFACE_MODEL.stat().st_size > 1_000_000:
        return SFACE_MODEL
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SFACE_MODEL.with_suffix('.onnx.part')
    for url in SFACE_URLS:
        try:
            logger.info('Téléchargement du modèle SFace…')
            urllib.request.urlretrieve(url, tmp)
            if tmp.exists() and tmp.stat().st_size > 1_000_000:
                tmp.replace(SFACE_MODEL)
                return SFACE_MODEL
        except Exception:
            logger.exception('Téléchargement SFace échoué (%s)', url)
        finally:
            if tmp.exists() and (not SFACE_MODEL.exists() or tmp.stat().st_size < 1_000_000):
                tmp.unlink(missing_ok=True)
    return SFACE_MODEL if SFACE_MODEL.exists() and SFACE_MODEL.stat().st_size > 1_000_000 else None


def _sface():
    """Charge FaceRecognizerSF une seule fois."""
    global _sface_recognizer
    if _sface_recognizer is not None:
        return _sface_recognizer
    cv2, _np = _require_cv()
    if not hasattr(cv2, 'FaceRecognizerSF'):
        return None
    path = _ensure_sface_model()
    if path is None:
        return None
    try:
        _sface_recognizer = cv2.FaceRecognizerSF.create(str(path), '')
    except Exception:
        logger.exception('Impossible de charger SFace')
        _sface_recognizer = None
    return _sface_recognizer


def _encode_histogram(img_bgr, x: int, y: int, w: int, h: int) -> list[float]:
    cv2, np = _require_cv()
    pad = int(min(w, h) * 0.12)
    y0, x0 = max(0, y - pad), max(0, x - pad)
    y1, x1 = min(img_bgr.shape[0], y + h + pad), min(img_bgr.shape[1], x + w + pad)
    roi = img_bgr[y0:y1, x0:x1]
    if roi.size == 0:
        return []
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
    luma = (small.astype('float32') / 255.0).flatten().tolist()
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    enc: list[float] = list(luma)
    for ch, bins in enumerate([16, 8, 8]):
        hist = cv2.calcHist([hsv], [ch], None, [bins], [0, 256])
        cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
        enc.extend(float(v[0]) for v in hist)
    enc.extend([0.0] * max(0, 128 - len(enc)))
    return _l2_normalize(enc[:128])


def _encode_sface(img_bgr, x: int, y: int, w: int, h: int, face_row=None) -> list[float]:
    cv2, np = _require_cv()
    rec = _sface()
    if rec is None:
        return []
    h_img, w_img = img_bgr.shape[:2]
    try:
        if face_row is not None:
            row = np.asarray(face_row, dtype='float32').reshape(-1)
            aligned = rec.alignCrop(img_bgr, row)
        else:
            y0, x0 = max(0, y), max(0, x)
            y1, x1 = min(h_img, y + h), min(w_img, x + w)
            crop = img_bgr[y0:y1, x0:x1]
            if crop.size == 0:
                return []
            aligned = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_AREA)
        feat = rec.feature(aligned)
        vec = [float(v) for v in np.asarray(feat).flatten().tolist()]
        return _l2_normalize(vec) if vec else []
    except Exception:
        logger.exception('Encodage SFace échoué')
        return []


def _encode_face_region(img_bgr, x: int, y: int, w: int, h: int, face_row=None) -> list[float]:
    feat = _encode_sface(img_bgr, x, y, w, h, face_row=face_row)
    if feat:
        return feat
    return _encode_histogram(img_bgr, x, y, w, h)


def _iou(a: dict, b: dict) -> float:
    ax2, ay2 = a['x'] + a['w'], a['y'] + a['h']
    bx2, by2 = b['x'] + b['w'], b['y'] + b['h']
    ix1, iy1 = max(a['x'], b['x']), max(a['y'], b['y'])
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    union = a['w'] * a['h'] + b['w'] * b['h'] - inter
    return inter / union if union else 0.0


def _dedupe_boxes(boxes: list[dict], iou_thresh: float = 0.28) -> list[dict]:
    boxes = sorted(
        boxes,
        key=lambda b: (float(b.get('score') or 0), b['w'] * b['h']),
        reverse=True,
    )
    kept: list[dict] = []
    for box in boxes:
        if any(_iou(box, k) > iou_thresh for k in kept):
            continue
        kept.append(box)
    return kept


def _clip_box(x, y, w, h, img_w, img_h) -> dict | None:
    x = int(round(x))
    y = int(round(y))
    w = int(round(w))
    h = int(round(h))
    if w < 8 or h < 8:
        return None
    x = max(0, min(x, img_w - 1))
    y = max(0, min(y, img_h - 1))
    w = min(w, img_w - x)
    h = min(h, img_h - y)
    if w < 8 or h < 8:
        return None
    return {'x': x, 'y': y, 'w': w, 'h': h}


def _is_plausible_face(img_bgr, box: dict) -> bool:
    cv2, np = _require_cv()
    h_img, w_img = img_bgr.shape[:2]
    x, y, w, h = box['x'], box['y'], box['w'], box['h']
    if w <= 0 or h <= 0:
        return False
    ratio = w / float(h)
    if ratio < 0.58 or ratio > 1.55:
        return False
    min_side = min(w_img, h_img)
    if min(w, h) < max(24, 0.05 * min_side):
        return False
    if w * h > 0.82 * w_img * h_img:
        return False
    roi = img_bgr[y : y + h, x : x + w]
    if roi.size == 0:
        return False
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    if float(np.std(gray)) < 14:
        return False
    return True


def _drop_tiny_relative(boxes: list[dict]) -> list[dict]:
    """Écarte les micro-détections (fenêtre, motif) à côté de vrais visages."""
    if len(boxes) <= 1:
        return boxes
    areas = [b['w'] * b['h'] for b in boxes]
    max_a = max(areas)
    return [b for b, a in zip(boxes, areas) if a >= 0.18 * max_a]


def _filter_detected_faces(img_bgr, boxes: list[dict]) -> list[dict]:
    plausible = [b for b in boxes if _is_plausible_face(img_bgr, b)]
    return _drop_tiny_relative(_dedupe_boxes(plausible))


def _detect_yunet(img_bgr) -> list[dict] | None:
    """Détecteur DNN YuNet. None = modèle indisponible."""
    if not YUNET_MODEL.exists() or YUNET_MODEL.stat().st_size < 100000:
        return None
    cv2, _np = _require_cv()
    if not hasattr(cv2, 'FaceDetectorYN'):
        return None
    h_img, w_img = img_bgr.shape[:2]
    side = max(h_img, w_img)
    scale = YUNET_MAX_SIDE / side if side > YUNET_MAX_SIDE else 1.0
    sw = max(32, int(w_img * scale) // 32 * 32)
    sh = max(32, int(h_img * scale) // 32 * 32)
    small = cv2.resize(img_bgr, (sw, sh), interpolation=cv2.INTER_AREA)
    scale_x, scale_y = sw / w_img, sh / h_img
    try:
        detector = cv2.FaceDetectorYN.create(
            str(YUNET_MODEL),
            '',
            (sw, sh),
            YUNET_SCORE,
            YUNET_NMS,
            20,
        )
        detector.setInputSize((sw, sh))
        _retval, faces = detector.detect(small)
    except Exception:
        logger.exception('YuNet a échoué, repli Haar')
        return None
    if faces is None or len(faces) == 0:
        return []
    boxes = []
    for row in faces:
        orig = [float(v) for v in row]
        orig[0] /= scale_x
        orig[1] /= scale_y
        orig[2] /= scale_x
        orig[3] /= scale_y
        for i in range(4, min(14, len(orig)), 2):
            orig[i] /= scale_x
            orig[i + 1] /= scale_y
        score = orig[-1] if len(orig) > 4 else 0.0
        if score < YUNET_SCORE:
            continue
        box = _clip_box(orig[0], orig[1], orig[2], orig[3], w_img, h_img)
        if not box:
            continue
        box['score'] = score
        box['face_row'] = orig
        boxes.append(box)
    return boxes


def _detect_haar_strict(img_bgr) -> list[dict]:
    """Repli : uniquement cascade frontale, seuils élevés (pas de profil)."""
    cv2, _np = _require_cv()
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    h, w = gray.shape
    min_side = max(40, int(min(w, h) * 0.08))
    boxes: list[dict] = []
    for name, neighbors in (
        ('haarcascade_frontalface_alt2.xml', 8),
        ('haarcascade_frontalface_default.xml', 7),
    ):
        path = cv2.data.haarcascades + name
        cascade = cv2.CascadeClassifier(path)
        if cascade.empty():
            continue
        found = cascade.detectMultiScale(
            gray,
            scaleFactor=1.12,
            minNeighbors=neighbors,
            minSize=(min_side, min_side),
            flags=cv2.CASCADE_SCALE_IMAGE,
        )
        for (x, y, fw, fh) in found:
            boxes.append({'x': int(x), 'y': int(y), 'w': int(fw), 'h': int(fh), 'score': 0.55})
    return boxes


def _detect_faces_cv(img_bgr) -> list[dict]:
    yunet = _detect_yunet(img_bgr)
    raw = yunet if yunet is not None else _detect_haar_strict(img_bgr)
    return _filter_detected_faces(img_bgr, raw)


def _gallery_vectors(personne) -> list[list[float]]:
    from .models import VisageDetecte

    vecs = []
    ref = list(personne.encoding_ref or [])
    if len(ref) >= 64:
        vecs.append(_l2_normalize(ref))
    for v in VisageDetecte.objects.filter(personne=personne, statut=VisageDetecte.Statut.VALIDE):
        enc = list(v.encoding or [])
        if len(enc) >= 64:
            vecs.append(_l2_normalize(enc))
    return vecs


def _best_cosine(encoding: list[float], personne) -> float:
    best = -1.0
    query = _l2_normalize(encoding)
    for ref in _gallery_vectors(personne):
        if len(ref) != len(query):
            continue
        best = max(best, _cosine(query, ref))
    return best


def suggest_personne(encoding: list[float], author, exclude_pk=None, *, used_pks=None):
    """Meilleure personne au-dessus du seuil cosine. None si inconnu."""
    from .models import Personne

    if not encoding or len(encoding) < 64:
        return None
    used = {str(pk) for pk in (used_pks or []) if pk}
    best_p = None
    best_score = COSINE_THRESHOLD
    query = _l2_normalize(encoding)
    for p in Personne.objects.filter(author=author):
        if exclude_pk and str(p.pk) == str(exclude_pk):
            continue
        if str(p.pk) in used:
            continue
        score = _best_cosine(query, p)
        if score >= best_score:
            best_score = score
            best_p = p
    return best_p


def match_encodings_to_personnes(encodings: list[list[float]], author) -> list:
    """1 visage = 1 personne : le meilleur score gagne, pas de doublon sur la photo."""
    from .models import Personne

    personnes = list(Personne.objects.filter(author=author))
    pairs = []
    for i, enc in enumerate(encodings):
        if not enc or len(enc) < 64:
            continue
        query = _l2_normalize(enc)
        for p in personnes:
            score = _best_cosine(query, p)
            if score >= COSINE_THRESHOLD:
                pairs.append((score, i, p))
    pairs.sort(key=lambda t: t[0], reverse=True)
    assigned = [None] * len(encodings)
    used = set()
    for score, i, p in pairs:
        pid = str(p.pk)
        if assigned[i] is not None or pid in used:
            continue
        assigned[i] = (p, score)
        used.add(pid)
    return assigned


def update_personne_encoding(personne) -> None:
    from .models import VisageDetecte

    visages = [
        v
        for v in VisageDetecte.objects.filter(personne=personne, statut=VisageDetecte.Statut.VALIDE)
        if v.encoding and len(v.encoding) >= 64
    ]
    if not visages:
        personne.encoding_ref = []
        personne.save(update_fields=['encoding_ref', 'updated_at'])
        return
    length = max(len(v.encoding) for v in visages)
    usable = [v.encoding for v in visages if len(v.encoding) == length]
    if not usable:
        return
    n = len(usable)
    avg = [sum(row[i] for row in usable) / n for i in range(length)]
    personne.encoding_ref = _l2_normalize(avg)
    personne.save(update_fields=['encoding_ref', 'updated_at'])


def album_photos_avec(personne):
    """Album automatique « Photos avec {nom} »."""
    from .models import Album

    titre = f'Photos avec {personne.nom}'
    album = Album.objects.filter(author=personne.author, personne=personne, est_auto=True).first()
    if album:
        if album.titre != titre:
            album.titre = titre
            album.save(update_fields=['titre', 'updated_at'])
        return album
    return Album.objects.create(
        author=personne.author,
        titre=titre,
        description=f'Galerie automatique des photos où {personne.nom} apparaît.',
        personne=personne,
        est_auto=True,
    )


def attach_photo_to_personne_album(photo, personne) -> None:
    album = album_photos_avec(personne)
    if not photo.album_id:
        photo.album = album
        photo.save(update_fields=['album', 'updated_at'])


def compress_and_save(upload_file) -> bytes:
    data = upload_file.read()
    return _compress_image(data)


def apply_image_bytes(photo, data: bytes, filename: str = 'photo.jpg') -> None:
    jpeg = _compress_image(data)
    photo.image.save(filename, ContentFile(jpeg), save=False)
    thumb = make_thumbnail(jpeg)
    photo.miniature.save(f'thumb-{filename}', ContentFile(thumb), save=False)
    if not photo.date_prise:
        photo.date_prise = timezone.localdate()


def sync_photos_from_entries(user) -> int:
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
                'date_prise': entry.entry_date,
                'statut_detection': Photo.StatutDetection.EN_ATTENTE,
            },
        )
        if was_created:
            created += 1
        elif not photo.titre:
            photo.titre = entry.title
            photo.save(update_fields=['titre', 'updated_at'])
    return created


def user_has_face_consent(user) -> bool:
    return bool(getattr(user, 'consentement_reconnaissance_faciale', False))


def run_detection_job(photo_id, *, notify: bool = True) -> None:
    from .models import Photo

    try:
        photo = Photo.objects.select_related('author', 'entree').get(pk=photo_id)
    except Photo.DoesNotExist:
        return
    try:
        detect_faces(photo, notify=notify)
    except FaceConsentRequired:
        photo.statut_detection = Photo.StatutDetection.ERREUR
        photo.erreur_detection = 'Consentement reconnaissance faciale requis.'
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])
    except Exception as exc:
        logger.exception('Détection photo %s', photo_id)
        photo.statut_detection = Photo.StatutDetection.ERREUR
        photo.erreur_detection = str(exc)[:500]
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])


def detect_faces(photo, *, notify: bool = True) -> list:
    from .models import Photo, VisageDetecte
    from .services import NotificationService

    if not user_has_face_consent(photo.author):
        raise FaceConsentRequired(
            'Activez le consentement reconnaissance faciale pour lancer la détection.'
        )

    photo.statut_detection = Photo.StatutDetection.EN_COURS
    photo.erreur_detection = ''
    photo.source = 'opencv'
    photo.save(update_fields=['statut_detection', 'erreur_detection', 'source', 'updated_at'])

    try:
        field = photo.resolve_file()
        if not field:
            raise ValueError('Aucun fichier image trouvé.')

        img = _open_image_cv(field)
        if img is None:
            raise ValueError("Impossible de décoder l'image.")

        h_img, w_img = img.shape[:2]
        if h_img == 0 or w_img == 0:
            raise ValueError('Image vide.')

        photo.visages.filter(est_manuel=False, statut=VisageDetecte.Statut.AUTO).delete()

        raw_faces = _detect_faces_cv(img)
        existing = [
            {
                'x': int(v.x / 100 * w_img),
                'y': int(v.y / 100 * h_img),
                'w': int(v.largeur / 100 * w_img),
                'h': int(v.hauteur / 100 * h_img),
            }
            for v in photo.visages.exclude(statut=VisageDetecte.Statut.REJETE)
        ]
        if existing:
            raw_faces = [f for f in raw_faces if not any(_iou(f, e) > 0.35 for e in existing)]
        encoded = []
        for face in raw_faces:
            encoding = _encode_face_region(
                img,
                face['x'],
                face['y'],
                face['w'],
                face['h'],
                face_row=face.get('face_row'),
            )
            encoded.append((face, encoding))
        matches = match_encodings_to_personnes([enc for _f, enc in encoded], photo.author)
        created_visages = []
        unnamed = 0

        for (face, encoding), match in zip(encoded, matches):
            x_px, y_px, w_px, h_px = face['x'], face['y'], face['w'], face['h']
            cx, cy = x_px + w_px / 2, y_px + h_px / 2
            bw, bh = w_px * 1.18, h_px * 1.28
            bx = max(0, cx - bw / 2)
            by = max(0, cy - bh / 2)
            bw = min(w_img - bx, bw)
            bh = min(h_img - by, bh)
            suggestion, match_score = (match if match else (None, 0.0))
            detect_score = float(face.get('score') or 0.7)
            confiance = round((match_score if suggestion else detect_score) * 100, 1)
            v = VisageDetecte.objects.create(
                photo=photo,
                personne=suggestion,
                x=round(bx / w_img * 100, 2),
                y=round(by / h_img * 100, 2),
                largeur=round(bw / w_img * 100, 2),
                hauteur=round(bh / h_img * 100, 2),
                confiance=confiance,
                encoding=encoding,
                statut=VisageDetecte.Statut.AUTO,
                est_manuel=False,
            )
            created_visages.append(v)
            if suggestion:
                attach_photo_to_personne_album(photo, suggestion)
            else:
                unnamed += 1

        photo.statut_detection = Photo.StatutDetection.TERMINEE
        photo.erreur_detection = ''
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])

        if notify:
            n = len(raw_faces)
            titre = photo.titre or 'photo'
            if unnamed:
                NotificationService.envoyer(
                    photo.author,
                    'photo',
                    f'Nouvelle personne détectée sur « {titre} », voulez-vous la nommer ? '
                    f'({n} visage(s), {unnamed} non identifié(s))',
                )
            elif n:
                reconnus = sum(1 for v in created_visages if v.personne)
                NotificationService.envoyer(
                    photo.author,
                    'photo',
                    f'{n} visage(s) détecté(s) dans « {titre} » — {reconnus} reconnu(s).',
                )
            else:
                NotificationService.envoyer(
                    photo.author,
                    'photo',
                    f'Aucun visage détecté dans « {titre} ». Vous pouvez en ajouter un manuellement.',
                )
    except FaceConsentRequired:
        raise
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


def _refresh_visage_encoding(visage) -> list[float]:
    """Recalcule l’embedding SFace au moment du nommage (première empreinte fiable)."""
    field = visage.photo.resolve_file() if visage.photo_id else None
    if not field:
        return list(visage.encoding or [])
    img = _open_image_cv(field)
    if img is None:
        return list(visage.encoding or [])
    h_img, w_img = img.shape[:2]
    encoding = _encode_face_region(
        img,
        int(visage.x / 100 * w_img),
        int(visage.y / 100 * h_img),
        int(visage.largeur / 100 * w_img),
        int(visage.hauteur / 100 * h_img),
    )
    if encoding:
        visage.encoding = encoding
        visage.save(update_fields=['encoding', 'updated_at'])
    return encoding or list(visage.encoding or [])


def add_manual_face(photo, *, personne=None, x=20.0, y=20.0, largeur=25.0, hauteur=35.0):
    from .models import VisageDetecte

    field = photo.resolve_file()
    encoding = []
    if field:
        img = _open_image_cv(field)
        if img is not None:
            h_img, w_img = img.shape[:2]
            encoding = _encode_face_region(
                img,
                int(x / 100 * w_img),
                int(y / 100 * h_img),
                int(largeur / 100 * w_img),
                int(hauteur / 100 * h_img),
            )

    v = VisageDetecte.objects.create(
        photo=photo,
        personne=personne,
        x=max(0.0, min(100.0, float(x))),
        y=max(0.0, min(100.0, float(y))),
        largeur=max(1.0, min(100.0, float(largeur))),
        hauteur=max(1.0, min(100.0, float(hauteur))),
        confiance=100.0,
        encoding=encoding,
        statut=VisageDetecte.Statut.VALIDE if personne else VisageDetecte.Statut.AUTO,
        est_manuel=True,
    )
    if personne:
        if encoding:
            update_personne_encoding(personne)
        attach_photo_to_personne_album(photo, personne)
    return v


def assign_personne(visage, personne, *, statut=None):
    from .models import VisageDetecte

    old_personne = visage.personne
    visage.personne = personne
    if statut is None:
        statut = VisageDetecte.Statut.VALIDE if personne else VisageDetecte.Statut.AUTO
    visage.statut = statut
    visage.save(update_fields=['personne', 'statut', 'updated_at'])
    if personne:
        _refresh_visage_encoding(visage)
        update_personne_encoding(personne)
        attach_photo_to_personne_album(visage.photo, personne)
    if old_personne and old_personne != personne:
        update_personne_encoding(old_personne)
    return visage


def nommer_visage(visage, nom: str, *, author, relation: str = ''):
    from .models import Personne, VisageDetecte

    nom = (nom or '').strip()[:120]
    if not nom:
        raise ValueError('Indiquez un nom.')
    personne = Personne.objects.filter(author=author, nom__iexact=nom).first()
    if not personne:
        personne = Personne.objects.create(
            author=author,
            nom=nom,
            relation=relation or Personne.Relation.AUTRE,
        )
    return assign_personne(visage, personne, statut=VisageDetecte.Statut.VALIDE)


def rejeter_visage(visage):
    from .models import VisageDetecte

    return assign_personne(visage, None, statut=VisageDetecte.Statut.REJETE)


def merge_personnes(personne_source, personne_cible) -> None:
    from .models import Album, VisageDetecte

    VisageDetecte.objects.filter(personne=personne_source).update(personne=personne_cible)
    Album.objects.filter(personne=personne_source).update(personne=personne_cible)
    update_personne_encoding(personne_cible)
    album_photos_avec(personne_cible)
    personne_source.delete()


def delete_biometric_data(personne) -> None:
    from .models import VisageDetecte

    VisageDetecte.objects.filter(personne=personne).update(encoding=[])
    personne.encoding_ref = []
    personne.save(update_fields=['encoding_ref', 'updated_at'])
