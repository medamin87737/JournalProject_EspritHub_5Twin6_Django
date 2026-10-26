"""Assistant IA EspritHub via OpenRouter (modèles gratuits) ou Groq en secours."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from django.conf import settings

SYSTEM_PROMPT = """Tu es l’assistant officiel d’EspritHub Journal, une application Django de journal personnel privé (étudiants EspritHub / 5TWIN).

Tu connais l’application et tu aides l’utilisateur en français, de façon claire et courte.

Fonctionnalités :
- Compte : inscription, connexion, profil, photo, vérif e-mail, 2FA (QR/OTP), reset mot de passe, désactiver/supprimer compte
- Journal : créer/modifier/supprimer des entrées, lieu, humeur, tags, photo, note vocale, verrouillage
- IA texte : aide à l’écriture, auto-tags, détection d’humeur, prompt du jour
- Voix : enregistrement, transcription, locuteurs (« Qui parle »), musique/beat
- Photos & personnes : albums, personnes, visages
- Illustrations IA et résumés narratifs
- Rappels, notifications, bilan, souvenirs, export CSV
- Météo dans l’en-tête (popup avec carte et prévisions)
- Accessibilité : navigation clavier, skip-link, ARIA, contrastes

Règles :
- Ne révèle jamais de secrets, clés API ou données d’autres utilisateurs.
- Si tu ne sais pas, dis-le et propose où cliquer dans l’app (ex. Profil, Journal → Nouvelle entrée).
- Réponses structurées, listes courtes, pas de blabla.
"""


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 45) -> dict:
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _extract_message(data: dict) -> str:
    choices = data.get('choices') or []
    if not choices:
        raise ValueError('Réponse IA vide')
    msg = (choices[0].get('message') or {}).get('content') or ''
    text = msg.strip() if isinstance(msg, str) else str(msg).strip()
    if not text:
        raise ValueError('Réponse IA vide')
    return text


def ask_assistant(user_message: str, history: list[dict] | None = None) -> tuple[str, str]:
    """Retourne (réponse, fournisseur)."""
    message = (user_message or '').strip()
    if not message:
        raise ValueError('Message vide')
    if len(message) > 2000:
        raise ValueError('Message trop long (2000 caractères max)')

    messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]
    for item in (history or [])[-8:]:
        role = item.get('role')
        content = (item.get('content') or '').strip()
        if role in ('user', 'assistant') and content:
            messages.append({'role': role, 'content': content[:2000]})
    messages.append({'role': 'user', 'content': message})

    openrouter_key = (getattr(settings, 'OPENROUTER_API_KEY', '') or '').strip()
    if openrouter_key:
        model = getattr(settings, 'OPENROUTER_MODEL', 'openrouter/free') or 'openrouter/free'
        data = _post_json(
            'https://openrouter.ai/api/v1/chat/completions',
            {
                'model': model,
                'messages': messages,
                'temperature': 0.4,
                'max_tokens': 700,
            },
            {
                'Authorization': f'Bearer {openrouter_key}',
                'Content-Type': 'application/json',
                'HTTP-Referer': 'https://esprithub.local',
                'X-Title': 'EspritHub Journal Assistant',
            },
        )
        return _extract_message(data), 'openrouter'

    groq_key = (getattr(settings, 'GROQ_API_KEY', '') or '').strip()
    if groq_key:
        data = _post_json(
            'https://api.groq.com/openai/v1/chat/completions',
            {
                'model': 'llama-3.1-8b-instant',
                'messages': messages,
                'temperature': 0.4,
                'max_tokens': 700,
            },
            {
                'Authorization': f'Bearer {groq_key}',
                'Content-Type': 'application/json',
            },
        )
        return _extract_message(data), 'groq'

    raise RuntimeError(
        'Aucune clé IA configurée. Ajoutez OPENROUTER_API_KEY (ou GROQ_API_KEY) dans .env'
    )
