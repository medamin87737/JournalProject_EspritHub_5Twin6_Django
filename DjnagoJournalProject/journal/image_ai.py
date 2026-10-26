"""IA Module 4 — Illustrations 100 % gratuites (Groq prompt + AI Horde image)."""

from __future__ import annotations

import base64
import io
import time
from datetime import datetime

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from . import ai as journal_ai
from .ai import AIUnavailable
from .models import ImageGeneree

HORDE_API = 'https://stablehorde.net/api/v2'
HORDE_CLIENT = 'EspritHub:1.0'

STYLE_PRESETS = {
    ImageGeneree.Style.AQUARELLE: (
        'watercolor painting, soft washes, delicate paper texture, gentle brush strokes, '
        'artistic watercolor journal illustration'
    ),
    ImageGeneree.Style.REALISTE: (
        'photorealistic, natural lighting, detailed photography, cinematic depth of field, '
        'realistic scene'
    ),
    ImageGeneree.Style.ILLUSTRATION: (
        'modern digital illustration, clean lines, warm editorial style, '
        'storybook illustration, polished artwork'
    ),
}

MOOD_TO_STYLE = {
    'rayonnant': ImageGeneree.Style.AQUARELLE,
    'heureux': ImageGeneree.Style.AQUARELLE,
    'paisible': ImageGeneree.Style.ILLUSTRATION,
    'calme': ImageGeneree.Style.ILLUSTRATION,
    'difficile': ImageGeneree.Style.REALISTE,
}

def image_gen_ready():
    """AI Horde — gratuit, clé anonyme par défaut (aucune carte)."""
    return True


def monthly_quota_limit():
    return int(getattr(settings, 'ILLUSTRATION_MONTHLY_QUOTA', 30) or 30)


def generations_this_month(user):
    now = timezone.localtime()
    start = timezone.make_aware(datetime(now.year, now.month, 1))
    return ImageGeneree.objects.filter(
        entree__author=user,
        created_at__gte=start,
        statut=ImageGeneree.Statut.TERMINEE,
    ).count()


def quota_remaining(user):
    return max(0, monthly_quota_limit() - generations_this_month(user))


def suggest_style(mood: str = '', title: str = '', content: str = '') -> dict:
    """Suggest a style from mood (rule) + optional Groq refinement."""
    mood = (mood or '').strip().lower()
    suggested = MOOD_TO_STYLE.get(mood, ImageGeneree.Style.ILLUSTRATION)
    raison = {
        ImageGeneree.Style.AQUARELLE: 'Humeur douce / lumineuse → aquarelle.',
        ImageGeneree.Style.REALISTE: 'Humeur difficile → rendu réaliste, plus ancré.',
        ImageGeneree.Style.ILLUSTRATION: 'Ton calme / narratif → illustration éditoriale.',
    }.get(suggested, 'Style illustration par défaut.')

    if journal_ai.llm_configured() and (title or content or mood):
        try:
            data = journal_ai._generate_json(
                f"""Tu choisis UN style d'illustration pour un journal intime.
Styles autorisés EXACTEMENT : aquarelle, realiste, illustration
Contexte :
- humeur : {mood or '(vide)'}
- titre : {title or '(vide)'}
- texte : {(content or '')[:600] or '(vide)'}
Réponds UNIQUEMENT en JSON : {{"style": "aquarelle|realiste|illustration", "raison": "phrase courte FR"}}""",
                temperature=0.3,
            )
            style = (data.get('style') or '').strip().lower()
            if style in dict(ImageGeneree.Style.choices):
                suggested = style
                raison = (data.get('raison') or raison).strip()
        except AIUnavailable:
            pass

    return {
        'style': suggested,
        'style_label': dict(ImageGeneree.Style.choices).get(suggested, suggested),
        'raison': raison,
        'styles': [{'value': v, 'label': l} for v, l in ImageGeneree.Style.choices],
    }


def _local_prompt(*, title='', content='', mood='', tags=None, style_hint='') -> str:
    """Prompt local sans API — titre + extrait + style."""
    tags = tags or []
    bits = [
        (title or '').strip(),
        (content or '').strip()[:280],
        (mood or '').strip(),
        ', '.join(tags[:6]),
        style_hint,
        'no text in image',
    ]
    return ', '.join(b for b in bits if b)[:800]


def build_prompt_from_entry(*, title='', content='', mood='', tags=None, style='') -> str:
    """Construit un prompt image (Groq si dispo, sinon local 100 % offline)."""
    tags = tags or []
    style_key = style if style in STYLE_PRESETS else ImageGeneree.Style.ILLUSTRATION
    style_hint = STYLE_PRESETS[style_key]

    if not journal_ai.llm_configured():
        return _local_prompt(title=title, content=content, mood=mood, tags=tags, style_hint=style_hint)

    try:
        data = journal_ai._generate_json(
            f"""Tu es un directeur artistique. Crée UN prompt d'image en ANGLAIS (max 60 mots)
pour illustrer une entrée de journal intime. Pas de texte dans l'image, pas de logos.
Style requis : {style_hint}
Contexte :
- titre : {title or '(vide)'}
- humeur : {mood or '(vide)'}
- tags : {', '.join(tags) if tags else '(aucun)'}
- texte : {(content or '')[:900] or '(vide)'}
Réponds UNIQUEMENT en JSON : {{"prompt": "..."}}""",
            temperature=0.7,
        )
        prompt = (data.get('prompt') or '').strip()
        if prompt:
            if style_hint.lower() not in prompt.lower():
                prompt = f'{prompt}, {style_hint}'
            return prompt[:800]
    except AIUnavailable:
        pass
    return _local_prompt(title=title, content=content, mood=mood, tags=tags, style_hint=style_hint)


def generate_image_bytes(prompt: str) -> tuple[bytes, str]:
    """Génère une image 100 % gratuite via AI Horde (30–90 s typiques)."""
    return _generate_horde(prompt), 'ai_horde'


def _horde_headers():
    key = getattr(settings, 'AI_HORDE_API_KEY', '') or '0000000000'
    return {'apikey': key, 'Client-Agent': HORDE_CLIENT, 'Content-Type': 'application/json'}


def _generate_horde(prompt: str) -> bytes:
    """AI Horde — réseau communautaire, gratuit, sans carte bancaire."""
    payload = {
        'prompt': (prompt or 'journal illustration')[:1000],
        'params': {
            'width': 512,
            'height': 512,
            'steps': 20,
            'n': 1,
            'sampler_name': 'k_euler',
            'cfg_scale': 7,
        },
        'nsfw': False,
        'censor_nsfw': True,
        'models': ['stable_diffusion'],
        'r2': True,
    }
    try:
        start = requests.post(
            f'{HORDE_API}/generate/async',
            json=payload,
            headers=_horde_headers(),
            timeout=60,
        )
    except requests.RequestException as exc:
        raise AIUnavailable(f'AI Horde injoignable : {exc}') from exc
    if start.status_code not in (200, 202):
        raise AIUnavailable(f'AI Horde refus : {start.status_code} {start.text[:160]}')
    job_id = (start.json() or {}).get('id')
    if not job_id:
        raise AIUnavailable('AI Horde : pas d’identifiant de job.')

    deadline = time.time() + 180
    while time.time() < deadline:
        time.sleep(3)
        try:
            check = requests.get(
                f'{HORDE_API}/generate/check/{job_id}',
                headers=_horde_headers(),
                timeout=30,
            )
        except requests.RequestException:
            continue
        if check.status_code >= 400:
            continue
        info = check.json() or {}
        if info.get('faulted'):
            raise AIUnavailable('AI Horde : génération échouée côté worker.')
        if not info.get('done'):
            continue
        status = requests.get(
            f'{HORDE_API}/generate/status/{job_id}',
            headers=_horde_headers(),
            timeout=60,
        )
        gens = (status.json() or {}).get('generations') or []
        if not gens:
            raise AIUnavailable('AI Horde : aucune image renvoyée.')
        img_ref = gens[0].get('img') or ''
        if not img_ref:
            raise AIUnavailable('AI Horde : référence image vide.')
        if img_ref.startswith('http'):
            img_resp = requests.get(img_ref, timeout=60)
            if img_resp.status_code >= 400 or not img_resp.content:
                raise AIUnavailable('AI Horde : téléchargement image échoué.')
            return img_resp.content
        try:
            return base64.b64decode(img_ref)
        except Exception as exc:
            raise AIUnavailable('AI Horde : image base64 invalide.') from exc

    raise AIUnavailable('AI Horde : délai dépassé (file d’attente trop longue).')


def _to_webp_bytes(raw: bytes) -> bytes:
    """Normalise en WebP (évite les blocages Windows sur .png/.jpg)."""
    try:
        from PIL import Image
    except ImportError:
        return raw
    try:
        img = Image.open(io.BytesIO(raw))
        if img.mode not in ('RGB', 'RGBA'):
            img = img.convert('RGBA' if 'A' in img.getbands() else 'RGB')
        out = io.BytesIO()
        img.save(out, format='WEBP', quality=88)
        data = out.getvalue()
        return data or raw
    except Exception:
        return raw


def save_image_to_model(illustration: ImageGeneree, raw: bytes, source: str):
    payload = _to_webp_bytes(raw)
    name = f'illu_{illustration.pk}_{timezone.now().strftime("%H%M%S")}.webp'
    illustration.image.save(name, ContentFile(payload), save=False)
    illustration.source = source
    illustration.statut = ImageGeneree.Statut.TERMINEE
    illustration.erreur = ''
    illustration.save()
    return illustration
