"""Services IA du module 1 — Gemini uniquement (clé gratuite Google AI Studio)."""

from __future__ import annotations

import json
import math
import re

from django.conf import settings

from .models import EntreeJournal

MOOD_VALUES = {choice.value for choice in EntreeJournal.Mood}


class AIUnavailable(Exception):
    """Clé manquante, quota, ou erreur réseau/API réelle."""


def gemini_configured():
    return bool(getattr(settings, 'GEMINI_API_KEY', '') or '')


def _client_model(model_name='gemini-3.8-flash'):
    if not gemini_configured():
        raise AIUnavailable(
            'Aucune clé Gemini configurée. Créez une clé gratuite sur '
            'https://aistudio.google.com/apikey puis définissez GEMINI_API_KEY.'
        )
    try:
        import google.generativeai as genai
    except ImportError as exc:
        raise AIUnavailable('Le paquet google-generativeai n’est pas installé.') from exc
    genai.configure(api_key=settings.GEMINI_API_KEY)
    return genai, genai.GenerativeModel(model_name)


def _generate_json(prompt, *, temperature=0.7):
    genai, model = _client_model()
    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                response_mime_type='application/json',
            ),
        )
    except Exception as exc:  # réseau, quota, clé invalide…
        msg = str(exc)
        if '429' in msg or 'quota' in msg.lower():
            raise AIUnavailable(
                'Quota Gemini dépassé (gratuit). Réessayez plus tard ou créez une nouvelle clé : '
                'https://aistudio.google.com/apikey'
            ) from exc
        raise AIUnavailable(f'Appel Gemini impossible : {exc}') from exc
    text = (getattr(response, 'text', None) or '').strip()
    if not text:
        raise AIUnavailable('Gemini a renvoyé une réponse vide.')
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}|\[.*\]', text, re.DOTALL)
        if not match:
            raise AIUnavailable('Réponse Gemini non JSON.')
        return json.loads(match.group(0))


def prompt_du_jour(user, today):
    """Une question personnelle pour démarrer l’écriture aujourd’hui."""
    prenom = (user.first_name or user.username or 'ami').strip()
    data = _generate_json(
        f"""Tu es un compagnon d'écriture bienveillant pour un journal personnel en français (Tunisie).
Génère UNE seule question courte et personnelle pour aider {prenom} à écrire le {today.isoformat()}.
Réponds UNIQUEMENT en JSON : {{"prompt": "..."}}
Pas de conseils longs, une question ouverte seulement.""",
        temperature=0.9,
    )
    prompt = (data.get('prompt') or '').strip()
    if not prompt:
        raise AIUnavailable('Prompt du jour vide.')
    return prompt


def aide_ecriture(*, title='', mood='', entry_date='', content=''):
    """Propose 3 pistes / questions pour continuer l’entrée."""
    data = _generate_json(
        f"""Tu aides quelqu'un à écrire son journal intime en français.
Contexte :
- titre : {title or '(vide)'}
- humeur : {mood or '(non précisée)'}
- date : {entry_date or '(aujourd’hui)'}
- début de texte : {(content or '')[:800] or '(vide)'}

Propose exactement 3 pistes courtes (questions ou amorces) pour enrichir l’écriture.
Réponds UNIQUEMENT en JSON : {{"pistes": ["...", "...", "..."]}}""",
        temperature=0.8,
    )
    pistes = [str(p).strip() for p in (data.get('pistes') or []) if str(p).strip()]
    if len(pistes) < 1:
        raise AIUnavailable('Aucune piste reçue de Gemini.')
    return pistes[:3]


def auto_tags(*, title='', content=''):
    """Suggère 3 à 5 tags (mots courts, minuscules, sans #)."""
    data = _generate_json(
        f"""Analyse cette entrée de journal et propose 3 à 5 tags courts en français (un mot ou deux max).
Titre : {title or '(vide)'}
Texte : {(content or '')[:2000] or '(vide)'}
Réponds UNIQUEMENT en JSON : {{"tags": ["tag1", "tag2", ...]}}
Tags en minuscules, sans #, pertinents seulement.""",
        temperature=0.4,
    )
    tags = []
    for raw in data.get('tags') or []:
        name = str(raw).strip().lstrip('#').lower()
        if name and name not in tags:
            tags.append(name)
    if not tags:
        raise AIUnavailable('Aucun tag suggéré.')
    return tags[:5]


def detecter_humeur(*, title='', content=''):
    """Propose une humeur parmi les choix du projet."""
    allowed = ', '.join(sorted(MOOD_VALUES))
    data = _generate_json(
        f"""Déduis l'humeur dominante de cette entrée de journal.
Choisis EXACTEMENT une valeur parmi : {allowed}
Titre : {title or '(vide)'}
Texte : {(content or '')[:2000] or '(vide)'}
Réponds UNIQUEMENT en JSON : {{"humeur": "...", "raison": "phrase courte"}}""",
        temperature=0.2,
    )
    mood = (data.get('humeur') or '').strip().lower()
    if mood not in MOOD_VALUES:
        raise AIUnavailable(f'Humeur invalide renvoyée : {mood!r}')
    return {'humeur': mood, 'raison': (data.get('raison') or '').strip()}


def embed_text(text):
    """Retourne un vecteur d’embedding Gemini (liste de floats)."""
    text = (text or '').strip()
    if not text:
        raise AIUnavailable('Texte vide : impossible de calculer un embedding.')
    genai, _ = _client_model()
    try:
        result = genai.embed_content(
            model='models/gemini-embedding-001',
            content=text[:6000],
            task_type='semantic_similarity',
        )
    except Exception as exc:
        raise AIUnavailable(f'Embedding Gemini impossible : {exc}') from exc
    vector = result.get('embedding') if isinstance(result, dict) else getattr(result, 'embedding', None)
    if not vector:
        raise AIUnavailable('Embedding vide.')
    return list(vector)


def cosine_similarity(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def update_entry_embedding(entry):
    """Calcule et enregistre l’embedding d’une entrée (texte réel uniquement)."""
    text = f'{entry.title}\n{entry.content}\n{entry.get_mood_display()}\n{", ".join(entry.tag_list)}'
    if not (entry.title or entry.content):
        return None
    vector = embed_text(text)
    entry.embedding = vector
    type(entry).objects.filter(pk=entry.pk).update(embedding=vector)
    return vector


def entrees_similaires(entry, *, limit=5):
    """Retrouve d’autres entrées du même auteur proches en sens/émotion."""
    vector = entry.embedding or None
    if not vector:
        vector = update_entry_embedding(entry)
    candidates = (
        type(entry)
        .objects.filter(author=entry.author)
        .exclude(pk=entry.pk)
        .exclude(embedding=[])
    )
    scored = []
    for other in candidates:
        if not other.embedding:
            continue
        score = cosine_similarity(vector, other.embedding)
        if score >= 0.45:
            scored.append((score, other))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [{'entry': e, 'score': round(s, 3)} for s, e in scored[:limit]]



