"""Emojis locaux (Twemoji SVG) pour humeurs et sentiments voix."""

from __future__ import annotations

from django.templatetags.static import static

# Fichiers dans static/img/emojis/
MOOD_EMOJIS = {
    'rayonnant': 'rayonnant.svg',
    'heureux': 'heureux.svg',
    'paisible': 'paisible.svg',
    'calme': 'calme.svg',
    'difficile': 'difficile.svg',
}

SENTIMENT_EMOJIS = {
    'positive': 'positive.svg',
    'neutral': 'neutral.svg',
    'negative': 'negative.svg',
    'pending': 'pending.svg',
}

SENTIMENT_TO_MOOD = {
    'positive': 'heureux',
    'neutral': 'calme',
    'negative': 'difficile',
}

MOOD_TO_SENTIMENT = {
    'rayonnant': 'positive',
    'heureux': 'positive',
    'paisible': 'neutral',
    'calme': 'neutral',
    'difficile': 'negative',
}


def emoji_static(filename: str) -> str:
    return static(f'img/emojis/{filename}')


def mood_emoji_url(mood: str) -> str:
    name = MOOD_EMOJIS.get((mood or '').strip().lower())
    return emoji_static(name) if name else ''


def sentiment_emoji_url(key: str) -> str:
    name = SENTIMENT_EMOJIS.get((key or '').strip().lower()) or SENTIMENT_EMOJIS['pending']
    return emoji_static(name)


def enrich_sentiment(payload: dict) -> dict:
    """Ajoute emoji_url / mood_suggeree pour l’UI."""
    if not payload:
        return {}
    out = dict(payload)
    key = (out.get('key') or out.get('label_en') or 'neutral').strip().lower()
    if key not in SENTIMENT_EMOJIS:
        key = 'neutral'
    out['key'] = key
    out['emoji'] = key
    out['emoji_url'] = sentiment_emoji_url(key)
    mood = (out.get('mood') or SENTIMENT_TO_MOOD.get(key) or '').strip().lower()
    if mood in MOOD_EMOJIS:
        out['mood'] = mood
        out['mood_emoji_url'] = mood_emoji_url(mood)
    return out
