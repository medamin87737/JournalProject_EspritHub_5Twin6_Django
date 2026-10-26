"""Services IA du module 1 — Gemini + fallback Groq (100% gratuit)."""

from __future__ import annotations

import json
import math
import re

import requests
from django.conf import settings

from .models import EntreeJournal

MOOD_VALUES = {choice.value for choice in EntreeJournal.Mood}
GROQ_CHAT_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODEL = 'openai/gpt-oss-20b'


class AIUnavailable(Exception):
    """Clé manquante, quota, ou erreur réseau/API réelle."""


def gemini_configured():
    return bool(getattr(settings, 'GEMINI_API_KEY', '') or '')


def groq_configured():
    return bool(getattr(settings, 'GROQ_API_KEY', '') or '')


def llm_configured():
    """Au moins un LLM texte gratuit (Gemini ou Groq)."""
    return gemini_configured() or groq_configured()


def _client_model(model_name='gemini-1.5-flash'):
    if not gemini_configured():
        raise AIUnavailable(
            'Aucune clé Gemini. Utilisez Groq (gratuit) : https://console.groq.com/keys'
        )
    try:
        import google.generativeai as genai
    except ImportError as exc:
        raise AIUnavailable('Le paquet google-generativeai n’est pas installé.') from exc
    genai.configure(api_key=settings.GEMINI_API_KEY)
    return genai, genai.GenerativeModel(model_name)


def _parse_json_text(text: str):
    text = (text or '').strip()
    if not text:
        raise AIUnavailable('Réponse LLM vide.')
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}|\[.*\]', text, re.DOTALL)
        if not match:
            raise AIUnavailable('Réponse LLM non JSON.')
        return json.loads(match.group(0))


def _generate_json_gemini(prompt, *, temperature=0.7):
    genai, model = _client_model()
    response = model.generate_content(
        prompt,
        generation_config=genai.types.GenerationConfig(
            temperature=temperature,
            response_mime_type='application/json',
        ),
    )
    return _parse_json_text(getattr(response, 'text', None) or '')


def _generate_json_groq(prompt, *, temperature=0.7):
    if not groq_configured():
        raise AIUnavailable(
            'GROQ_API_KEY manquante. Créez une clé 100% gratuite (sans CB) : '
            'https://console.groq.com/keys'
        )
    try:
        response = requests.post(
            GROQ_CHAT_URL,
            headers={
                'Authorization': f'Bearer {settings.GROQ_API_KEY}',
                'Content-Type': 'application/json',
            },
            json={
                'model': GROQ_MODEL,
                'temperature': temperature,
                'response_format': {'type': 'json_object'},
                'messages': [
                    {
                        'role': 'system',
                        'content': 'Tu réponds UNIQUEMENT en JSON valide, sans markdown.',
                    },
                    {'role': 'user', 'content': prompt},
                ],
            },
            timeout=60,
        )
    except requests.RequestException as exc:
        raise AIUnavailable(f'Groq injoignable : {exc}') from exc
    if response.status_code >= 400:
        raise AIUnavailable(f'Groq erreur {response.status_code} : {response.text[:250]}')
    body = response.json()
    try:
        text = body['choices'][0]['message']['content']
    except (KeyError, IndexError, TypeError) as exc:
        raise AIUnavailable(f'Réponse Groq invalide : {body!r}') from exc
    return _parse_json_text(text)


def _generate_json(prompt, *, temperature=0.7):
    """Gemini d’abord, puis Groq (gratuit) si quota / erreur."""
    errors = []
    if gemini_configured():
        try:
            return _generate_json_gemini(prompt, temperature=temperature)
        except Exception as exc:
            msg = str(exc)
            if '429' in msg or 'quota' in msg.lower():
                errors.append('Gemini: quota dépassé')
            else:
                errors.append(f'Gemini: {msg[:120]}')
    if groq_configured():
        try:
            return _generate_json_groq(prompt, temperature=temperature)
        except AIUnavailable as exc:
            errors.append(str(exc))
    if groq_configured() or gemini_configured():
        raise AIUnavailable(
            'IA texte indisponible. '
            + (' | '.join(errors) if errors else '')
            + ' Clé Groq gratuite : https://console.groq.com/keys'
        )
    raise AIUnavailable(
        'Aucune clé LLM. Ajoutez GROQ_API_KEY (100% gratuit, sans carte) : '
        'https://console.groq.com/keys'
    )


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





def suggerer_titre(*, content=''):
    """Axe 3 — Suggère un titre court et percutant à partir du contenu rédigé."""
    text = (content or '').strip()
    if not text:
        return 'Nouvelle journée'
    if llm_configured():
        try:
            data = _generate_json(
                f"""Trouve un titre court, évocateur et percutant (4 à 7 mots maximum) pour cette entrée de journal intime.
Texte : {text[:1500]}
Réponds UNIQUEMENT en JSON : {{"titre": "..."}}
Pas de guillemets autour du titre dans le JSON, titre en français.""",
                temperature=0.6,
            )
            titre = (data.get('titre') or '').strip().strip('"').strip("'")
            if titre:
                return titre
        except Exception:
            pass
    # Fallback local sans IA
    first_line = text.split('\n')[0].strip()
    words = first_line.split()
    if len(words) <= 7 and len(first_line) > 3:
        return first_line.capitalize()
    return ' '.join(words[:6]).capitalize() + '…'


def extraire_intentions(*, content=''):
    """
    Axe 3 — Suivi d'objectifs et intentions :
    Extrait les engagements d'action ("je dois...", "je veux...", "il faut...")
    pour les transformer en rappels ou tâches concrètes.
    """
    text = (content or '').strip()
    if not text:
        return []

    if llm_configured():
        try:
            data = _generate_json(
                f"""Analyse ce texte de journal personnel et repère les intentions, engagements ou objectifs concrets mentionnés (ex: "je dois appeler X", "demain je veux faire Y", "il faut que j'organise Z").
Texte : {text[:2000]}
Réponds UNIQUEMENT en JSON au format :
{{"objectifs": [
    {{"title": "Action concise à faire", "note": "Contexte court ou citation"}}
]}}
Si aucun objectif ou tâche n'est mentionné, renvoie {{"objectifs": []}}.""",
                temperature=0.3,
            )
            objs = data.get('objectifs') or []
            cleaned = []
            for item in objs:
                t = str(item.get('title') or '').strip()
                if t:
                    cleaned.append({
                        'title': t[:140],
                        'note': str(item.get('note') or '')[:300],
                    })
            if cleaned:
                return cleaned
        except Exception:
            pass

    # Fallback par règles Regex (sans clé IA)
    pattern = re.compile(
        r"(?:(?:je\s+dois|je\s+veux|il\s+faut\s+que\s+je|j['’]aimerais|je\s+vais)\s+)([^.,;!?\n]+)",
        re.IGNORECASE
    )
    found = []
    for match in pattern.finditer(text):
        action = match.group(1).strip()
        if len(action) > 5 and action not in [f['title'] for f in found]:
            found.append({
                'title': action[:100].capitalize(),
                'note': f"Repéré dans le journal : « {match.group(0).strip()} »",
            })
    return found[:5]


def traduire_texte(texte: str, target_lang: str = 'ar') -> str:
    """Axe 6 — Traduit un texte en Arabe ('ar') ou Anglais ('en')."""
    text = (texte or '').strip()
    if not text:
        return ''
    lang_name = 'Arabe (en écriture arabe avec mise en page soignée)' if target_lang == 'ar' else 'Anglais'
    if llm_configured():
        try:
            data = _generate_json(
                f"""Traduis fidèlement ce résumé de journal personnel en {lang_name}.
Conserve la structure en paragraphes ou puces.
Texte source (français) :
{text[:3000]}

Réponds UNIQUEMENT en JSON : {{"traduction": "..."}}""",
                temperature=0.3,
            )
            trad = (data.get('traduction') or '').strip()
            if trad:
                return trad
        except Exception:
            pass
    return f"[Traduction en {lang_name} indisponible sans clé API GEMINI ou GROQ]"


def generer_enrichissements_resume(
    *,
    entries_text: str,
    resume_type: str,
    ton: str = 'neutre',
    previous_context: str = '',
    dominant_mood: str = '',
) -> dict:
    """
    Axes 4 & 5 — IA Récit Enrichi :
    - Ton personnalisé (neutre, poétique, humoristique, lettre à soi-même)
    - Mémoire longue (contexte glissant de la période précédente)
    - Citation marquante
    - Mot du mois / de la période + justification
    - Moments positifs (gratitude)
    - Sujets récurrents
    """
    ton_instructions = {
        'poetique': "Adopte un ton poétique, délicat, attentif aux sensations, à la beauté des petits instants et aux lumières.",
        'humoristique': "Adopte un ton humoristique, complice, bienveillant avec une touche d'auto-dérision sympathique.",
        'lettre': "Rédige sous forme de lettre chaleureuse à soi-même (ex: 'Cher moi-même, cette période a été marquée par...').",
        'neutre': "Adopte un ton élégant, fluide, réflexif et bienveillant, comme un récit de vie captivant.",
    }
    instruction_ton = ton_instructions.get(ton, ton_instructions['neutre'])

    if llm_configured():
        try:
            prompt = f"""Tu es un biographe personnel bienveillant. Tu rédiges le {resume_type} d'une personne à partir de ses entrées de journal.

INSTRUCTION DE STYLE (TON) : {instruction_ton}

MÉMOIRE DU PASSÉ (Contexte des 7 jours précédents) :
{previous_context or "Aucun contexte antérieur disponible pour l'instant."}
Utilise cette mémoire pour assurer la continuité narrative si pertinent (ex: 'Comme la semaine passée...').

ENTRÉES DE LA PÉRIODE À RÉSUMER :
{entries_text[:3500]}

Génère une réponse UNIQUEMENT en JSON valide suivant ce format strict :
{{
  "recit": "Le récit narratif rédigé selon le ton demandé (en 3 à 5 paragraphes riches et fluides)",
  "citation_marquante": "La phrase textuelle la plus belle, marquante ou émouvante présente dans les entrées",
  "mot_totem": "Un unique mot symbolique résumant cette période (ex: Résilience, Sérénité, Élan, Partage)",
  "mot_justification": "Une phrase expliquant pourquoi ce mot reflète particulièrement cette période",
  "moments_positifs": ["Moment positif 1", "Moment positif 2", "Moment positif 3"],
  "sujets_recurrents": ["Sujet ou personne 1", "Sujet ou préoccupation 2"]
}}"""
            data = _generate_json(prompt, temperature=0.7)
            if data and data.get('recit'):
                return {
                    'recit': str(data.get('recit')).strip(),
                    'citation_marquante': str(data.get('citation_marquante') or '')[:280].strip().strip('"'),
                    'mot_totem': str(data.get('mot_totem') or '')[:40].strip().capitalize(),
                    'mot_justification': str(data.get('mot_justification') or '')[:250].strip(),
                    'moments_positifs': [str(m).strip() for m in (data.get('moments_positifs') or []) if str(m).strip()][:3],
                    'sujets_recurrents': [str(s).strip() for s in (data.get('sujets_recurrents') or []) if str(s).strip()][:4],
                }
        except Exception:
            pass

    return {}
