"""Module 5 — Détection (YuNet) + Reconnaissance (ArcFace MobileFaceNet via ONNX).

Pipeline :
  1. YuNet        → boîtes visages dans l'image
  2. ArcFace ONNX → embedding 512-dim par visage (99%+ précision LFW)
  3. Cosine similarity contre les embeddings de référence des Personne connues
  4. Match  → assigne la Personne existante + met à jour son embedding
  5. No match → crée Personne "Inconnu N" avec cet embedding comme référence
  6. Album automatique "Photos avec [Nom]" créé/mis à jour
  7. Notification avec résumé
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from .models import Album, Personne, Photo, VisageDetecte
from .services import NotificationService

try:
    import numpy as np
except Exception:  # Module 5 optionnel — runserver OK sans numpy (ou install cassée)
    np = None  # type: ignore[assignment]


def _require_numpy():
    if np is None:
        raise RuntimeError(
            "Module 5 nécessite numpy. Installez: pip install numpy opencv-python-headless onnxruntime"
        )
    return np

# ── Chemins modèles ──────────────────────────────────────────────────────────
_BASE              = Path(__file__).parent.parent
_DETECT_MODEL      = str(_BASE / 'face_detection_yunet.onnx')
_RECOGNIZE_MODEL   = str(_BASE / 'w600k_mbf.onnx')

# Seuil cosine : > 0.35 → même personne (ArcFace MobileFaceNet)
_COSINE_THRESHOLD  = 0.35

# ── Singletons thread-safe ───────────────────────────────────────────────────
_lock             = threading.Lock()
_detector         = None
_detector_ready   = False
_recognizer       = None   # onnxruntime.InferenceSession
_recognizer_ready = False


def _get_detector():
    global _detector, _detector_ready
    if _detector_ready:
        return _detector
    with _lock:
        if _detector_ready:
            return _detector
        try:
            os.environ.setdefault('OPENCV_LOG_LEVEL', 'ERROR')
            import cv2, warnings  # noqa
            warnings.filterwarnings('ignore')
            if os.path.exists(_DETECT_MODEL):
                _detector = cv2.FaceDetectorYN_create(
                    _DETECT_MODEL, '', (320, 320),
                    score_threshold=0.6, nms_threshold=0.3, top_k=5000,
                )
        except Exception:
            _detector = None
        _detector_ready = True
    return _detector


def _get_recognizer():
    global _recognizer, _recognizer_ready
    if _recognizer_ready:
        return _recognizer
    with _lock:
        if _recognizer_ready:
            return _recognizer
        try:
            import onnxruntime as ort  # noqa
            if os.path.exists(_RECOGNIZE_MODEL):
                _recognizer = ort.InferenceSession(
                    _RECOGNIZE_MODEL,
                    providers=['CPUExecutionProvider'],
                )
        except Exception:
            _recognizer = None
        _recognizer_ready = True
    return _recognizer


def opencv_available() -> bool:
    return _get_detector() is not None


def recognition_available() -> bool:
    return np is not None and _get_recognizer() is not None


# ── Sync entrées → photos ────────────────────────────────────────────────────

def sync_photos_from_entries(user) -> int:
    from .models import EntreeJournal  # noqa
    created = 0
    for entry in EntreeJournal.objects.filter(author=user).exclude(photo=''):
        photo, was_created = Photo.objects.get_or_create(
            author=user, entree=entry,
            defaults={'titre': entry.title, 'source': 'entree',
                      'statut_detection': Photo.StatutDetection.EN_ATTENTE},
        )
        if was_created:
            created += 1
        elif not photo.titre:
            photo.titre = entry.title
            photo.save(update_fields=['titre', 'updated_at'])
    return created


# ── Détection YuNet ──────────────────────────────────────────────────────────

def _detect_boxes(img_bgr) -> list[dict]:
    import cv2  # noqa
    detector = _get_detector()
    if detector is None:
        return []
    h, w = img_bgr.shape[:2]
    detector.setInputSize((w, h))
    _, faces = detector.detect(img_bgr)
    if faces is None:
        return []
    results = []
    for face in faces:
        fx, fy, fw, fh = float(face[0]), float(face[1]), float(face[2]), float(face[3])
        fx, fy = max(0.0, fx), max(0.0, fy)
        fw = min(fw, w - fx)
        fh = min(fh, h - fy)
        results.append({
            'x':        round(fx * 100 / w, 2),
            'y':        round(fy * 100 / h, 2),
            'largeur':  round(fw * 100 / w, 2),
            'hauteur':  round(fh * 100 / h, 2),
            'confiance': round(float(face[-1]) * 100, 1),
        })
    return results


# ── Reconnaissance ArcFace ───────────────────────────────────────────────────

def _preprocess_face(img_bgr, box: dict) -> 'np.ndarray | None':
    """
    Découpe et normalise le patch visage pour ArcFace :
    112×112 RGB, float32, normalisé [-1, 1], shape (1, 3, 112, 112).
    """
    np = _require_numpy()
    import cv2  # noqa
    h_img, w_img = img_bgr.shape[:2]
    x  = int(box['x']       * w_img / 100)
    y  = int(box['y']       * h_img / 100)
    bw = int(box['largeur'] * w_img / 100)
    bh = int(box['hauteur'] * h_img / 100)

    # Marge 20%
    mx, my = int(bw * 0.2), int(bh * 0.2)
    x1 = max(0, x - mx);        y1 = max(0, y - my)
    x2 = min(w_img, x + bw + mx); y2 = min(h_img, y + bh + my)

    patch = img_bgr[y1:y2, x1:x2]
    if patch.size == 0:
        return None

    # BGR → RGB, resize 112×112
    rgb = cv2.cvtColor(patch, cv2.COLOR_BGR2RGB)
    face = cv2.resize(rgb, (112, 112))

    # Normalisation [-1, 1]
    arr = face.astype(np.float32) / 127.5 - 1.0

    # HWC → CHW → NCHW
    arr = arr.transpose(2, 0, 1)[np.newaxis]
    return arr


def _embed_face(img_bgr, box: dict) -> list[float] | None:
    """Retourne l'embedding ArcFace 512-dim normalisé L2."""
    np = _require_numpy()
    rec = _get_recognizer()
    if rec is None:
        return None

    blob = _preprocess_face(img_bgr, box)
    if blob is None:
        return None

    input_name  = rec.get_inputs()[0].name
    output_name = rec.get_outputs()[0].name
    emb = rec.run([output_name], {input_name: blob})[0][0]  # shape (512,)

    # Normalisation L2
    norm = np.linalg.norm(emb)
    if norm < 1e-6:
        return None
    emb = emb / norm
    return emb.tolist()


def _cosine_sim(a: list[float], b: list[float]) -> float:
    np = _require_numpy()
    if len(a) != len(b):
        return 0.0
    va = np.array(a, dtype=np.float32)
    vb = np.array(b, dtype=np.float32)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom < 1e-6:
        return 0.0
    return float(np.dot(va, vb) / denom)


# ── Regroupement ─────────────────────────────────────────────────────────────

def _get_or_create_auto_album(user, personne: Personne) -> Album:
    titre = f'Photos de {personne.nom}'
    album, _ = Album.objects.get_or_create(
        author=user, titre=titre,
        defaults={'description': f'Album généré automatiquement — {personne.nom}'},
    )
    return album


def _match_personne(user, embedding: list[float]) -> Personne | None:
    emb_dim = len(embedding)
    best_score    = _COSINE_THRESHOLD
    best_personne = None
    for p in Personne.objects.filter(author=user).exclude(encoding_ref=[]):
        ref = p.encoding_ref
        # Ignorer les encodages d'une dimension différente (ancienne version)
        if len(ref) != emb_dim:
            continue
        score = _cosine_sim(embedding, ref)
        if score > best_score:
            best_score    = score
            best_personne = p
    return best_personne


def _next_inconnu_name(user) -> str:
    existing = set(
        Personne.objects.filter(author=user, nom__startswith='Inconnu')
        .values_list('nom', flat=True)
    )
    i = 1
    while f'Inconnu {i}' in existing:
        i += 1
    return f'Inconnu {i}'


def _update_encoding_ref(personne: Personne, new_emb: list[float]) -> None:
    """Moyenne glissante de l'embedding de référence (reste normalisé)."""
    np = _require_numpy()
    if personne.encoding_ref:
        old = np.array(personne.encoding_ref, dtype=np.float32)
        new = np.array(new_emb, dtype=np.float32)
        avg = (old + new) / 2
        norm = np.linalg.norm(avg)
        avg = avg / norm if norm > 1e-6 else avg
        personne.encoding_ref = avg.tolist()
    else:
        personne.encoding_ref = new_emb
    personne.save(update_fields=['encoding_ref', 'updated_at'])


# ── Thread de détection ──────────────────────────────────────────────────────

def _run_detection(photo_pk: int, notify: bool) -> None:
    try:
        import django; django.setup()  # noqa
    except RuntimeError:
        pass

    try:
        photo = Photo.objects.get(pk=photo_pk)
    except Photo.DoesNotExist:
        return

    if _get_detector() is None:
        photo.statut_detection = Photo.StatutDetection.TERMINEE
        photo.source = 'local'
        photo.save(update_fields=['statut_detection', 'source', 'updated_at'])
        if notify:
            NotificationService.envoyer(
                photo.author, 'photo',
                f'Détection impossible pour « {photo.titre or "photo"} » — OpenCV non disponible.',
            )
        return

    photo.statut_detection = Photo.StatutDetection.EN_COURS
    photo.erreur_detection = ''
    photo.source = 'yunet+arcface' if recognition_available() else 'yunet'
    photo.save(update_fields=['statut_detection', 'erreur_detection', 'source', 'updated_at'])

    try:
        import cv2  # noqa
        field = photo.resolve_file()
        if not field:
            raise ValueError('Aucun fichier image.')
        img = cv2.imread(field.path)
        if img is None:
            raise ValueError(f'Impossible de lire : {field.path}')

        # Supprimer anciens visages auto
        photo.visages.filter(est_manuel=False).delete()

        boxes = _detect_boxes(img)
        personnes_vues: set[str] = set()

        for box in boxes:
            # Calcul embedding ArcFace
            embedding = _embed_face(img, box)

            # Reconnaissance : chercher une personne existante
            personne = _match_personne(photo.author, embedding) if embedding else None

            if personne is None:
                # Nouvelle personne inconnue
                nom = _next_inconnu_name(photo.author)
                personne = Personne.objects.create(
                    author=photo.author,
                    nom=nom,
                    encoding_ref=embedding or [],
                )
            else:
                # Mettre à jour l'embedding de référence
                if embedding:
                    _update_encoding_ref(personne, embedding)

            # Créer le VisageDetecte
            VisageDetecte.objects.create(
                photo=photo,
                personne=personne,
                x=box['x'], y=box['y'],
                largeur=box['largeur'], hauteur=box['hauteur'],
                confiance=box['confiance'],
                encoding=embedding or [],
                est_manuel=False,
            )
            personnes_vues.add(str(personne.pk))

            # Regroupement automatique dans l'album de la personne
            album = _get_or_create_auto_album(photo.author, personne)
            if not photo.album:
                photo.album = album
                photo.save(update_fields=['album', 'updated_at'])

        nb = len(boxes)
        photo.statut_detection = Photo.StatutDetection.TERMINEE
        photo.erreur_detection = ''
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])

        if notify:
            if nb > 0:
                noms = list(
                    Personne.objects.filter(pk__in=list(personnes_vues))
                    .values_list('nom', flat=True)
                )
                noms_str = ', '.join(noms[:3])
                if len(noms) > 3:
                    noms_str += f' et {len(noms) - 3} autre(s)'
                NotificationService.envoyer(
                    photo.author, 'photo',
                    f'{nb} visage{"s" if nb > 1 else ""} détecté{"s" if nb > 1 else ""} '
                    f'dans « {photo.titre or "photo"} » : {noms_str}. '
                    f'Albums mis à jour automatiquement.',
                )
            else:
                NotificationService.envoyer(
                    photo.author, 'photo',
                    f'Aucun visage détecté dans « {photo.titre or "photo"} ».',
                )

    except Exception as exc:
        photo.statut_detection = Photo.StatutDetection.ERREUR
        photo.erreur_detection = str(exc)[:500]
        photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])
        if notify:
            NotificationService.envoyer(
                photo.author, 'photo',
                f'Erreur détection « {photo.titre or "photo"} » : {str(exc)[:80]}',
            )


def detect_faces(photo: Photo, *, notify: bool = True) -> None:
    """Lance détection + reconnaissance + regroupement en thread de fond."""
    photo.statut_detection = Photo.StatutDetection.EN_COURS
    photo.erreur_detection = ''
    photo.save(update_fields=['statut_detection', 'erreur_detection', 'updated_at'])
    threading.Thread(target=_run_detection, args=(photo.pk, notify), daemon=True).start()


# ── Visages manuels ──────────────────────────────────────────────────────────

def add_manual_face(
    photo: Photo, *, personne=None,
    x: float = 20.0, y: float = 20.0,
    largeur: float = 25.0, hauteur: float = 35.0,
) -> VisageDetecte:
    v = VisageDetecte.objects.create(
        photo=photo, personne=personne,
        x=max(0.0, min(100.0, float(x))),
        y=max(0.0, min(100.0, float(y))),
        largeur=max(1.0, min(100.0, float(largeur))),
        hauteur=max(1.0, min(100.0, float(hauteur))),
        confiance=100.0, est_manuel=True,
    )
    if personne and not photo.album:
        photo.album = _get_or_create_auto_album(photo.author, personne)
        photo.save(update_fields=['album', 'updated_at'])
    return v


def assign_personne(visage: VisageDetecte, personne) -> VisageDetecte:
    """
    Assigne manuellement une personne à un visage.
    Met à jour son embedding de référence et son album automatiquement.
    """
    old_personne = visage.personne
    visage.personne = personne
    visage.save(update_fields=['personne', 'updated_at'])

    if personne and visage.encoding:
        _update_encoding_ref(personne, visage.encoding)
        photo = visage.photo
        album = _get_or_create_auto_album(photo.author, personne)
        if not photo.album:
            photo.album = album
            photo.save(update_fields=['album', 'updated_at'])

    return visage
