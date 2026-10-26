"""IA Module 2 — Notes vocales (Whisper HF, Gemini, AssemblyAI, Hume)."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
from django.conf import settings

from . import ai as journal_ai
from .ai import AIUnavailable

HF_WHISPER_URL = 'https://router.huggingface.co/hf-inference/models/openai/whisper-large-v3'
ASSEMBLYAI_BASE = 'https://api.assemblyai.com'
HUME_BATCH_URL = 'https://api.hume.ai/v0/batch/jobs'
GROQ_TRANSCRIBE_URL = 'https://api.groq.com/openai/v1/audio/transcriptions'
GROQ_WHISPER_MODEL = 'whisper-large-v3-turbo'


def hf_configured():
    """HF Inference est payant/crédits — désactivé par défaut (USE_HF_WHISPER=1 pour forcer)."""
    if not (getattr(settings, 'HF_TOKEN', '') or ''):
        return False
    return str(getattr(settings, 'USE_HF_WHISPER', '') or '').lower() in {'1', 'true', 'yes'}


def groq_stt_configured():
    return bool(getattr(settings, 'GROQ_API_KEY', '') or '')


def assemblyai_configured():
    return bool(getattr(settings, 'ASSEMBLYAI_API_KEY', '') or '')


def hume_configured():
    return bool(getattr(settings, 'HUME_API_KEY', '') or '')


def _mime_for(path: Path) -> str:
    ext = path.suffix.lower().lstrip('.')
    by_ext = {
        'webm': 'audio/webm',
        'ogg': 'audio/ogg',
        'oga': 'audio/ogg',
        'mp3': 'audio/mpeg',
        'm4a': 'audio/mp4',
        'mp4': 'audio/mp4',
        'wav': 'audio/wav',
        'aac': 'audio/aac',
    }.get(ext)
    # Sniff si l’extension ment (ex. .webm contenant du mp3 sous Windows).
    try:
        head = path.read_bytes()[:16]
    except OSError:
        head = b''
    if head.startswith(b'ID3') or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return 'audio/mpeg'
    if head.startswith(b'OggS'):
        return 'audio/ogg'
    if head.startswith(b'RIFF') and b'WAVE' in head:
        return 'audio/wav'
    if head.startswith(b'\x1aE\xdf\xa3'):
        return 'audio/webm'
    return by_ext or 'application/octet-stream'


def transcribe_whisper(audio_path: Path) -> dict:
    """
    Transcription FR/AR/EN via Hugging Face Inference (Whisper).
    Retourne {text, language}.
    """
    if not hf_configured():
        raise AIUnavailable(
            'HF_TOKEN manquant. Créez un token gratuit : https://huggingface.co/settings/tokens'
        )
    data = audio_path.read_bytes()
    if not data:
        raise AIUnavailable('Fichier audio vide.')
    headers = {
        'Authorization': f'Bearer {settings.HF_TOKEN}',
        'Content-Type': _mime_for(audio_path),
    }
    last_error = None
    for attempt in range(6):
        try:
            response = requests.post(HF_WHISPER_URL, headers=headers, data=data, timeout=180)
        except requests.RequestException as exc:
            raise AIUnavailable(f'Hugging Face injoignable : {exc}') from exc
        if response.status_code == 503:
            # Modèle en cours de chargement
            wait = min(20, 3 + attempt * 2)
            time.sleep(wait)
            last_error = response.text
            continue
        if response.status_code in {402, 429} or 'no remaining credits' in response.text.lower():
            raise AIUnavailable(
                'Crédits Hugging Face épuisés (Inference Providers). '
                'Rechargez sur https://huggingface.co/settings/billing '
                'ou le fallback AssemblyAI sera utilisé si configuré.'
            )
        if response.status_code >= 400:
            raise AIUnavailable(f'Whisper HF erreur {response.status_code} : {response.text[:300]}')
        payload = response.json()
        if isinstance(payload, dict) and payload.get('error'):
            err = str(payload['error'])
            if 'loading' in err.lower():
                time.sleep(5)
                last_error = err
                continue
            raise AIUnavailable(f'Whisper HF : {err}')
        text = ''
        language = ''
        if isinstance(payload, dict):
            text = (payload.get('text') or payload.get('generated_text') or '').strip()
            language = (payload.get('language') or '').strip().lower()[:10]
        elif isinstance(payload, str):
            text = payload.strip()
        if not text:
            raise AIUnavailable('Transcription Whisper vide.')
        if not language:
            language = _guess_language(text)
        return {'text': text, 'language': language}
    raise AIUnavailable(f'Whisper HF indisponible (cold start) : {last_error}')


def _guess_language(text: str) -> str:
    if re.search(r'[\u0600-\u06FF]', text):
        return 'ar'
    # Heuristique légère ; Gemini affinera au nettoyage si besoin
    sample = text.lower()
    fr_marks = sum(1 for w in ('le', 'la', 'de', 'et', 'je', 'pas', 'une', 'des') if f' {w} ' in f' {sample} ')
    en_marks = sum(1 for w in ('the', 'and', 'you', 'that', 'with', 'this') if f' {w} ' in f' {sample} ')
    if fr_marks >= en_marks and fr_marks > 0:
        return 'fr'
    if en_marks > fr_marks:
        return 'en'
    return 'fr'


def nettoyer_transcription(brute: str, langue: str = '') -> str:
    """Supprime euh, répétitions, faux départs — Gemini."""
    if not journal_ai.llm_configured():
        return (brute or '').strip()
    data = journal_ai._generate_json(
        f"""Tu nettoies une transcription de journal intime (langue={langue or 'auto'}).
Retire les hésitations (euh, ah, hmm), les répétitions inutiles et les faux départs.
Garde le sens, le ton et la langue d'origine. Ponctue correctement.
Texte :
{(brute or '')[:4000]}
Réponds UNIQUEMENT en JSON : {{"texte": "..."}}""",
        temperature=0.2,
    )
    texte = (data.get('texte') or '').strip()
    if not texte:
        raise AIUnavailable('Nettoyage Gemini vide.')
    return texte


def resumer_note_vocale(texte: str, langue: str = '') -> str:
    """Résumé court 1–2 phrases — Gemini."""
    if not journal_ai.llm_configured():
        return ''
    data = journal_ai._generate_json(
        f"""Résume cette note vocale de journal en 1 ou 2 phrases maximum (langue={langue or 'auto'}).
Texte :
{(texte or '')[:3500]}
Réponds UNIQUEMENT en JSON : {{"resume": "..."}}""",
        temperature=0.3,
    )
    return (data.get('resume') or '').strip()


def fusionner_texte_entree(existant: str, transcription: str) -> str:
    """Fusionne le texte déjà écrit et la transcription sans écraser — Gemini."""
    existant = (existant or '').strip()
    transcription = (transcription or '').strip()
    if not transcription:
        return existant
    if not existant:
        return transcription
    if transcription in existant:
        return existant
    fallback = f'{existant}\n\n{transcription}'.strip()
    if not journal_ai.llm_configured():
        return fallback
    try:
        data = journal_ai._generate_json(
            f"""Fusionne le texte déjà écrit d'une entrée de journal avec une nouvelle transcription vocale.
Règles : ne perds aucune info importante ; évite les doublons ; français naturel ; garde l'ordre chronologique logique.
Texte existant :
{existant[:3000]}

Transcription :
{transcription[:3000]}

Réponds UNIQUEMENT en JSON : {{"texte": "..."}}""",
            temperature=0.2,
        )
    except AIUnavailable:
        return fallback
    texte = (data.get('texte') or '').strip()
    return texte or fallback


def diariser_assemblyai(audio_path: Path) -> list:
    """
    Locuteurs via AssemblyAI (speaker_labels).
    Retourne [{speaker, text, start, end}, ...].
    """
    if not assemblyai_configured():
        raise AIUnavailable(
            'ASSEMBLYAI_API_KEY manquante. Créez une clé gratuite : https://www.assemblyai.com/dashboard/signup'
        )
    headers = {'authorization': settings.ASSEMBLYAI_API_KEY}
    try:
        upload = requests.post(
            f'{ASSEMBLYAI_BASE}/v2/upload',
            headers=headers,
            data=audio_path.read_bytes(),
            timeout=180,
        )
    except requests.RequestException as exc:
        raise AIUnavailable(f'Upload AssemblyAI impossible : {exc}') from exc
    if upload.status_code >= 400:
        raise AIUnavailable(f'Upload AssemblyAI {upload.status_code} : {upload.text[:300]}')
    audio_url = upload.json().get('upload_url')
    if not audio_url:
        raise AIUnavailable('AssemblyAI n’a pas renvoyé d’upload_url.')

    create = requests.post(
        f'{ASSEMBLYAI_BASE}/v2/transcript',
        headers={**headers, 'content-type': 'application/json'},
        json={
            'audio_url': audio_url,
            'speaker_labels': True,
            'language_detection': True,
            'sentiment_analysis': True,
        },
        timeout=60,
    )
    if create.status_code >= 400:
        raise AIUnavailable(f'AssemblyAI transcript {create.status_code} : {create.text[:300]}')
    transcript_id = create.json().get('id')
    if not transcript_id:
        raise AIUnavailable('AssemblyAI : id transcript manquant.')

    for _ in range(60):
        poll = requests.get(f'{ASSEMBLYAI_BASE}/v2/transcript/{transcript_id}', headers=headers, timeout=60)
        body = poll.json()
        status = body.get('status')
        if status == 'completed':
            utterances = []
            for u in body.get('utterances') or []:
                utterances.append(
                    {
                        'speaker': f"Locuteur {u.get('speaker', '?')}",
                        'text': (u.get('text') or '').strip(),
                        'start': u.get('start'),
                        'end': u.get('end'),
                    }
                )
            sentiments = []
            for s in body.get('sentiment_analysis_results') or []:
                sentiments.append(
                    {
                        'text': s.get('text'),
                        'sentiment': s.get('sentiment'),
                        'confidence': s.get('confidence'),
                    }
                )
            full_text = (body.get('text') or '').strip()
            if not full_text and utterances:
                full_text = ' '.join(u['text'] for u in utterances if u.get('text'))
            lang = (body.get('language_code') or '')[:10].lower()
            return {
                'text': full_text,
                'utterances': utterances,
                'sentiments': sentiments,
                'language': lang,
            }
        if status == 'error':
            raise AIUnavailable(f"AssemblyAI erreur : {body.get('error')}")
        time.sleep(3)
    raise AIUnavailable('AssemblyAI : délai dépassé.')


def transcription_ready():
    """Au moins une API de transcription gratuite est configurée."""
    return groq_stt_configured() or assemblyai_configured() or hf_configured()


def transcribe_groq(audio_path: Path) -> dict:
    """Whisper via Groq — 100% gratuit avec GROQ_API_KEY (sans CB)."""
    if not groq_stt_configured():
        raise AIUnavailable(
            'GROQ_API_KEY manquante. Clé gratuite : https://console.groq.com/keys'
        )
    data = audio_path.read_bytes()
    if not data:
        raise AIUnavailable('Fichier audio vide.')
    mime = _mime_for(audio_path)
    try:
        response = requests.post(
            GROQ_TRANSCRIBE_URL,
            headers={'Authorization': f'Bearer {settings.GROQ_API_KEY}'},
            files={'file': (audio_path.name, data, mime)},
            data={
                'model': GROQ_WHISPER_MODEL,
                'response_format': 'verbose_json',
                'temperature': '0',
            },
            timeout=180,
        )
    except requests.RequestException as exc:
        raise AIUnavailable(f'Groq Whisper injoignable : {exc}') from exc
    if response.status_code >= 400:
        # retry without verbose if model rejects
        if response.status_code == 400:
            response = requests.post(
                GROQ_TRANSCRIBE_URL,
                headers={'Authorization': f'Bearer {settings.GROQ_API_KEY}'},
                files={'file': (audio_path.name, data, mime)},
                data={'model': GROQ_WHISPER_MODEL, 'response_format': 'json'},
                timeout=180,
            )
        if response.status_code >= 400:
            raise AIUnavailable(f'Groq Whisper {response.status_code} : {response.text[:300]}')
    payload = response.json()
    text = (payload.get('text') or '').strip()
    language = (payload.get('language') or '').strip().lower()[:10]
    if not text:
        raise AIUnavailable('Groq Whisper : transcription vide.')
    if not language:
        language = _guess_language(text)
    return {'text': text, 'language': language, 'source': 'groq'}


def transcribe_best_effort(audio_path: Path) -> dict:
    """
    Transcription 100% free-tier :
    1) Groq Whisper  2) AssemblyAI  3) HF (optionnel, crédits payants).
    """
    errors = []
    if groq_stt_configured():
        try:
            return transcribe_groq(audio_path)
        except AIUnavailable as exc:
            errors.append(f'Groq: {exc}')
    if assemblyai_configured():
        try:
            dia = diariser_assemblyai(audio_path)
            text = (dia.get('text') or '').strip()
            if not text:
                return {
                    'text': '',
                    'language': (dia.get('language') or '')[:2],
                    'source': 'assemblyai',
                    'utterances': dia.get('utterances') or [],
                    'sentiments': dia.get('sentiments') or [],
                    'empty': True,
                }
            lang = (dia.get('language') or '')[:2]
            return {
                'text': text,
                'language': lang or _guess_language(text),
                'source': 'assemblyai',
                'utterances': dia.get('utterances') or [],
                'sentiments': dia.get('sentiments') or [],
            }
        except AIUnavailable as exc:
            errors.append(f'AssemblyAI: {exc}')
    if hf_configured():
        try:
            result = transcribe_whisper(audio_path)
            result['source'] = 'huggingface'
            return result
        except AIUnavailable as exc:
            errors.append(f'HF: {exc}')
    detail = ' | '.join(errors) if errors else 'GROQ_API_KEY ou ASSEMBLYAI_API_KEY manquante.'
    raise AIUnavailable(f'Transcription impossible. {detail}')


def normalize_sentiment(payload: dict) -> dict:
    """Uniformise le payload pour l’UI (label FR + clé EN + emoji local)."""
    if not payload:
        return {}
    from .emojis import enrich_sentiment

    raw = (payload.get('label') or payload.get('key') or '').strip().lower()
    mapping = {
        'positive': ('positive', 'Positif'),
        'positif': ('positive', 'Positif'),
        'pos': ('positive', 'Positif'),
        'negative': ('negative', 'Négatif'),
        'negatif': ('negative', 'Négatif'),
        'négatif': ('negative', 'Négatif'),
        'neutral': ('neutral', 'Neutre'),
        'neutre': ('neutral', 'Neutre'),
        # Hume / émotions → polarité
        'joy': ('positive', 'Positif'),
        'amusement': ('positive', 'Positif'),
        'excitement': ('positive', 'Positif'),
        'satisfaction': ('positive', 'Positif'),
        'love': ('positive', 'Positif'),
        'admiration': ('positive', 'Positif'),
        'triumph': ('positive', 'Positif'),
        'relief': ('positive', 'Positif'),
        'calmness': ('neutral', 'Neutre'),
        'concentration': ('neutral', 'Neutre'),
        'contemplation': ('neutral', 'Neutre'),
        'interest': ('neutral', 'Neutre'),
        'surprise': ('neutral', 'Neutre'),
        'sadness': ('negative', 'Négatif'),
        'anger': ('negative', 'Négatif'),
        'fear': ('negative', 'Négatif'),
        'anxiety': ('negative', 'Négatif'),
        'disappointment': ('negative', 'Négatif'),
        'distress': ('negative', 'Négatif'),
        'disgust': ('negative', 'Négatif'),
        'shame': ('negative', 'Négatif'),
        'guilt': ('negative', 'Négatif'),
        'horror': ('negative', 'Négatif'),
    }
    key, label_fr = mapping.get(raw, ('neutral', 'Neutre') if raw else ('neutral', 'Neutre'))
    # Si label déjà FR (Positif…) on le garde
    if payload.get('label') in {'Positif', 'Négatif', 'Neutre'}:
        label_fr = payload['label']
    out = dict(payload)
    out['key'] = key
    out['label'] = label_fr
    out['label_en'] = key
    return enrich_sentiment(out)


def mood_from_text_local(texte: str) -> dict:
    """
    Humeur parmi les 5 choix du journal — instantané, sans LLM.
    Retourne {humeur, sentiment_key, label, raison}.
    """
    t = (texte or '').lower()
    if not t.strip():
        return {}

    scores = {
        'rayonnant': 0,
        'heureux': 0,
        'paisible': 0,
        'calme': 0,
        'difficile': 0,
    }
    lex = {
        'rayonnant': (
            'rayonnant', 'passion', 'passionné', 'passionnee', 'génial', 'geniale',
            'extraordinaire', 'fantastique', 'incroyable', 'euphor', 'excité', 'excite',
            'enthousias', 'merveilleux', 'super content', 'trop bien', 'kiff',
        ),
        'heureux': (
            'heureux', 'heureuse', 'joie', 'content', 'contente', 'sourire', 'rire',
            'amour', 'amis', 'amie', 'merci', 'bonne journée', 'bon jour', 'plaisir',
            'motiv', 'positif', 'belle', 'bien', 'école', 'ecole', 'proche',
        ),
        'paisible': (
            'paisible', 'serein', 'sereine', 'apais', 'doux', 'douce', 'tranquill',
            'zen', 'harmonie', 'gratitude', 'reconnaissant',
        ),
        'calme': (
            'calme', 'neutre', 'normal', 'ordinaire', 'ok ', ' okay', 'rien de spécial',
            'rien de special', 'comme d’habitude', 'comme d\'habitude',
        ),
        'difficile': (
            'triste', 'mal', 'fatigue', 'fatigué', 'fatiguee', 'stress', 'peur',
            'colère', 'colere', 'énervé', 'enerve', 'difficile', 'douleur', 'pleur',
            'seul', 'seule', 'anxiété', 'anxiete', 'déprimé', 'deprimes', 'horrible',
            'nul', 'négatif', 'negatif', 'angoiss', 'déçu', 'decu', 'galère', 'galere',
        ),
    }
    for mood, words in lex.items():
        for w in words:
            if w in t:
                scores[mood] += 1

    # Renforts simples
    if 'passion' in t:
        scores['rayonnant'] += 2
    if 'ami' in t:
        scores['heureux'] += 1

    best = max(scores, key=scores.get)
    if scores[best] <= 0:
        best = 'calme'
        raison = 'Ton plutôt calme / neutre.'
    else:
        raisons = {
            'rayonnant': 'Énergie très positive dans vos paroles.',
            'heureux': 'Ton joyeux et positif détecté.',
            'paisible': 'Ton apaisé détecté.',
            'calme': 'Ton calme / neutre.',
            'difficile': 'Ton plus difficile détecté.',
        }
        raison = raisons[best]

    from .emojis import MOOD_TO_SENTIMENT

    sent_key = MOOD_TO_SENTIMENT.get(best, 'neutral')
    labels = {'positive': 'Positif', 'neutral': 'Neutre', 'negative': 'Négatif'}
    return {
        'humeur': best,
        'sentiment_key': sent_key,
        'label': labels[sent_key],
        'raison': raison,
        'source': 'local',
    }


def sentiment_from_text_local(texte: str) -> dict:
    """Heuristique locale FR — polarité + humeur, sans LLM."""
    mood = mood_from_text_local(texte)
    if not mood:
        return {}
    return normalize_sentiment(
        {
            'source': 'local',
            'label': mood['sentiment_key'],
            'key': mood['sentiment_key'],
            'raison': mood['raison'],
            'mood': mood['humeur'],
        }
    )


def sentiment_from_text_llm(texte: str) -> dict:
    """Sentiment depuis le texte transcrit — Groq/Gemini (gratuit)."""
    from . import ai as journal_ai

    texte = (texte or '').strip()
    if not texte or not journal_ai.llm_configured():
        raise AIUnavailable('Pas de texte / LLM pour le sentiment.')
    data = journal_ai._generate_json(
        f"""Analyse le sentiment dominant de cette note vocale transcrite.
Choisis EXACTEMENT une valeur : positive, neutral, negative
Texte :
{texte[:3000]}
Réponds UNIQUEMENT en JSON : {{"sentiment": "positive|neutral|negative", "raison": "phrase courte en français"}}""",
        temperature=0.1,
    )
    sent = (data.get('sentiment') or '').strip().lower()
    if sent not in {'positive', 'neutral', 'negative'}:
        raise AIUnavailable(f'Sentiment LLM invalide : {sent!r}')
    return normalize_sentiment(
        {
            'source': 'groq' if journal_ai.groq_configured() else 'gemini',
            'label': sent,
            'key': sent,
            'raison': (data.get('raison') or '').strip(),
            'top': [{'emotion': sent, 'score': 1.0}],
        }
    )


def sentiment_voix_best_effort(audio_path: Path, assembly_sentiments=None, texte: str = '') -> dict:
    """
    Sentiment voix (gratuit) :
    1) AssemblyAI  2) LLM sur le texte (Groq)  3) Hume si encore dispo.
    """
    fallback = normalize_sentiment(sentiment_from_assembly(assembly_sentiments or []))
    if fallback:
        return fallback
    if texte:
        try:
            return sentiment_from_text_llm(texte)
        except AIUnavailable:
            pass
    if hume_configured():
        try:
            return normalize_sentiment(sentiment_hume(audio_path))
        except AIUnavailable:
            pass
    raise AIUnavailable('Aucun sentiment voix disponible.')


def sentiment_hume(audio_path: Path) -> dict:
    """
    Prosodie / expressions vocales via Hume (peut être discontinué → 403).
    Retourne {top: [...], source}.
    """
    if not hume_configured():
        raise AIUnavailable(
            'HUME_API_KEY manquante. Créez une clé gratuite : https://app.hume.ai/keys'
        )
    headers = {'X-Hume-Api-Key': settings.HUME_API_KEY}
    files = {
        'file': (audio_path.name, audio_path.read_bytes(), _mime_for(audio_path)),
        'json': (None, json.dumps({'models': {'prosody': {}}}), 'application/json'),
    }
    try:
        job = requests.post(HUME_BATCH_URL, headers=headers, files=files, timeout=120)
    except requests.RequestException as exc:
        raise AIUnavailable(f'Hume injoignable : {exc}') from exc
    if job.status_code >= 400:
        raise AIUnavailable(f'Hume job {job.status_code} : {job.text[:400]}')
    job_id = (job.json() or {}).get('job_id') or (job.json() or {}).get('id')
    if not job_id:
        # Certaines réponses renvoient directement le job
        job_id = job.headers.get('Location', '').rstrip('/').split('/')[-1]
    if not job_id:
        raise AIUnavailable('Hume : job_id manquant.')

    predictions_url = f'{HUME_BATCH_URL}/{job_id}/predictions'
    for _ in range(40):
        pred = requests.get(predictions_url, headers=headers, timeout=60)
        if pred.status_code == 404 or pred.status_code == 425:
            time.sleep(2)
            continue
        if pred.status_code >= 400:
            # Essayer status
            st = requests.get(f'{HUME_BATCH_URL}/{job_id}', headers=headers, timeout=30)
            state = ((st.json() or {}).get('state') or {}).get('status') or ''
            if state.lower() in {'queued', 'in_progress', 'running'}:
                time.sleep(2)
                continue
            raise AIUnavailable(f'Hume predictions {pred.status_code} : {pred.text[:300]}')
        payload = pred.json()
        scores = _aggregate_hume_scores(payload)
        if scores:
            top = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:5]
            return {
                'source': 'hume',
                'top': [{'emotion': name, 'score': round(val, 4)} for name, val in top],
                'label': top[0][0] if top else '',
            }
        time.sleep(2)
    raise AIUnavailable('Hume : délai dépassé.')


def _aggregate_hume_scores(payload) -> dict:
    totals = {}
    items = payload if isinstance(payload, list) else [payload]
    for item in items:
        results = item.get('results') if isinstance(item, dict) else None
        if not results and isinstance(item, dict):
            results = item
        predictions = []
        if isinstance(results, dict):
            predictions = (
                results.get('predictions')
                or (((results.get('prosody') or {}).get('predictions')) if isinstance(results.get('prosody'), dict) else None)
                or []
            )
            # Format batch classique
            if not predictions and 'results' in results:
                pass
        # Nested: [{results: {predictions: [{models: {prosody: {grouped_predictions: [...]}}}]}}]
        for block in items:
            if not isinstance(block, dict):
                continue
            for pred in block.get('results', {}).get('predictions', []) if isinstance(block.get('results'), dict) else []:
                models = (pred.get('models') or {}) if isinstance(pred, dict) else {}
                prosody = models.get('prosody') or {}
                for group in prosody.get('grouped_predictions') or []:
                    for p in group.get('predictions') or []:
                        for emo in p.get('emotions') or []:
                            name = emo.get('name')
                            score = float(emo.get('score') or 0)
                            if name:
                                totals[name] = totals.get(name, 0) + score
    if totals:
        # moyenne approximative
        n = max(1, len(totals))
        # better normalize by count of samples - keep max for ranking
        return totals
    # Fallback parse émotions plates
    text = json.dumps(payload)
    for match in re.finditer(r'"name"\s*:\s*"([^"]+)"\s*,\s*"score"\s*:\s*([0-9.]+)', text):
        totals[match.group(1)] = totals.get(match.group(1), 0) + float(match.group(2))
    return totals


def sentiment_from_assembly(sentiments: list) -> dict:
    """Sentiment depuis les segments AssemblyAI."""
    if not sentiments:
        return {}
    counts = {}
    for s in sentiments:
        label = (s.get('sentiment') or '').lower()
        if label:
            counts[label] = counts.get(label, 0) + 1
    if not counts:
        return {}
    label = max(counts, key=counts.get)
    total = sum(counts.values()) or 1
    return normalize_sentiment(
        {
            'source': 'assemblyai',
            'label': label,
            'key': label,
            'counts': counts,
            'confidence': round(counts[label] / total, 2),
            'top': [{'emotion': label, 'score': round(counts[label] / total, 2)}],
        }
    )
