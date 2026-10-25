"""Module 3 — résumés & émotions SANS LLM (règles locales).

Les fonctions `generate_*` / `analyze_*` sont prêtes à être branchées plus tard
sur un GeminiService / Groq ; pour l’instant elles agrègent les entrées.
"""

from __future__ import annotations

from calendar import monthrange
from collections import Counter
from datetime import date, timedelta

from django.db.models import QuerySet
from django.utils import timezone

from .models import AnalyseEmotion, EntreeJournal, Resume
from .services import NotificationService

# Poids d’humeur pour un score 0–100 (local, pas d’IA).
MOOD_SCORE = {
    'rayonnant': 95,
    'heureux': 80,
    'paisible': 65,
    'calme': 55,
    'difficile': 25,
}

MOOD_TO_SENTIMENT = {
    'rayonnant': AnalyseEmotion.Sentiment.POSITIF,
    'heureux': AnalyseEmotion.Sentiment.POSITIF,
    'paisible': AnalyseEmotion.Sentiment.NEUTRE,
    'calme': AnalyseEmotion.Sentiment.NEUTRE,
    'difficile': AnalyseEmotion.Sentiment.NEGATIF,
}

TYPE_TITLES = {
    Resume.Type.JOUR: 'Résumé du jour',
    Resume.Type.SEMAINE: 'Résumé de la semaine',
    Resume.Type.MOIS: 'Résumé du mois',
}


def period_bounds(resume_type: str, ref: date | None = None) -> tuple[date, date]:
    """Calcule (début, fin) inclusifs pour jour / semaine / mois."""
    ref = ref or timezone.localdate()
    if resume_type == Resume.Type.JOUR:
        return ref, ref
    if resume_type == Resume.Type.SEMAINE:
        start = ref - timedelta(days=ref.weekday())  # lundi
        return start, start + timedelta(days=6)
    if resume_type == Resume.Type.MOIS:
        last = monthrange(ref.year, ref.month)[1]
        return date(ref.year, ref.month, 1), date(ref.year, ref.month, last)
    return ref, ref


def entries_for_period(user, start: date, end: date) -> QuerySet:
    return (
        EntreeJournal.objects.filter(author=user, entry_date__gte=start, entry_date__lte=end)
        .order_by('entry_date', 'created_at')
    )


def build_resume_contenu(entries, resume_type: str, start: date, end: date) -> str:
    """
    Récit local (sans IA) : en-tête + puces par entrée.
    Remplaçable plus tard par un prompt Gemini/Groq JSON.
    """
    title = TYPE_TITLES.get(resume_type, 'Résumé')
    if start == end:
        periode = start.strftime('%d/%m/%Y')
    else:
        periode = f'{start.strftime("%d/%m/%Y")} – {end.strftime("%d/%m/%Y")}'

    lines = [
        f'{title} ({periode})',
        '',
        f'{entries.count()} entrée(s) sur cette période.',
        '',
    ]
    if not entries.exists():
        lines.append('Aucune entrée à résumer pour cette période.')
        lines.append('(Génération locale — branchez l’IA plus tard pour un récit narratif.)')
        return '\n'.join(lines)

    lines.append('Fil des moments :')
    for entry in entries:
        mood = entry.get_mood_display() if entry.mood else 'sans humeur'
        excerpt = (entry.content or '').strip().replace('\n', ' ')
        if len(excerpt) > 180:
            excerpt = excerpt[:177] + '…'
        if not excerpt:
            excerpt = '(pas de texte)'
        lines.append(
            f'• {entry.entry_date.strftime("%d/%m")} — {entry.title} [{mood}] : {excerpt}'
        )

    moods = [e.mood for e in entries if e.mood]
    if moods:
        top = Counter(moods).most_common(1)[0][0]
        label = dict(EntreeJournal.Mood.choices).get(top, top)
        lines.extend(['', f'Humeur dominante (calcul local) : {label}.'])

    lines.extend(['', '—', 'Généré localement (sans IA). Vous pouvez éditer ce texte librement.'])
    return '\n'.join(lines)


def analyze_emotions_from_entries(entries) -> dict:
    """
    Analyse locale des émotions à partir des humeurs des entrées.
    Retourne un dict prêt pour AnalyseEmotion + graphique.
    """
    moods = [e.mood for e in entries if e.mood]
    labels = dict(EntreeJournal.Mood.choices)
    counts = Counter(moods)
    total = sum(counts.values())

    breakdown = []
    for mood, count in counts.most_common():
        breakdown.append(
            {
                'key': mood,
                'label': labels.get(mood, mood),
                'count': count,
                'percent': round(count * 100 / total) if total else 0,
            }
        )

    if not moods:
        return {
            'sentiment': AnalyseEmotion.Sentiment.NEUTRE,
            'emotion_principale': '',
            'score': 50.0,
            'details': {'breakdown': [], 'method': 'local', 'nb_avec_humeur': 0},
        }

    top_mood, _ = counts.most_common(1)[0]
    scores = [MOOD_SCORE.get(m, 50) for m in moods]
    avg = sum(scores) / len(scores)

    # Sentiment : majoritaire si ≥ 60 %, sinon mixte
    top_share = counts[top_mood] / total
    if top_share >= 0.6:
        sentiment = MOOD_TO_SENTIMENT.get(top_mood, AnalyseEmotion.Sentiment.NEUTRE)
    else:
        sentiment = AnalyseEmotion.Sentiment.MIXTE

    return {
        'sentiment': sentiment,
        'emotion_principale': top_mood,
        'score': round(avg, 1),
        'details': {
            'breakdown': breakdown,
            'method': 'local',
            'nb_avec_humeur': total,
            'top_share': round(top_share * 100),
        },
    }


def save_analyse(resume: Resume, payload: dict) -> AnalyseEmotion:
    analyse, _ = AnalyseEmotion.objects.update_or_create(
        resume=resume,
        defaults={
            'sentiment': payload['sentiment'],
            'emotion_principale': payload.get('emotion_principale') or '',
            'score': float(payload.get('score') or 0),
            'details': payload.get('details') or {},
        },
    )
    return analyse


def generate_resume(
    user,
    resume_type: str,
    *,
    ref: date | None = None,
    resume: Resume | None = None,
    notify: bool = True,
) -> Resume:
    """
    Crée ou régénère un résumé + analyse (local, synchrone).
    Si `resume` est fourni, régénère son contenu (sauf si on force seulement le type/période).
    """
    if resume_type not in dict(Resume.Type.choices):
        resume_type = Resume.Type.JOUR

    if resume is not None:
        start, end = resume.periode_debut, resume.periode_fin
        resume_type = resume.type
        target = resume
    else:
        start, end = period_bounds(resume_type, ref)
        target = Resume(
            author=user,
            type=resume_type,
            periode_debut=start,
            periode_fin=end,
            statut=Resume.Statut.EN_COURS,
            source='local',
        )

    target.statut = Resume.Statut.EN_COURS
    target.erreur = ''
    target.save()

    try:
        qs = entries_for_period(user, start, end)
        contenu = build_resume_contenu(qs, resume_type, start, end)
        payload = analyze_emotions_from_entries(list(qs))

        target.contenu = contenu
        target.nb_entrees = qs.count()
        target.modifie_manuellement = False
        target.statut = Resume.Statut.TERMINE
        target.source = 'local'
        target.erreur = ''
        target.save()

        save_analyse(target, payload)

        if notify:
            NotificationService.envoyer(
                user,
                'resume',
                f'Votre résumé {target.get_type_display().lower()} est prêt ({target.periode_label}).',
            )
    except Exception as exc:
        target.statut = Resume.Statut.ERREUR
        target.erreur = str(exc)[:500]
        target.save(update_fields=['statut', 'erreur', 'updated_at'])
        if notify:
            NotificationService.envoyer(
                user,
                'resume',
                f'Erreur lors du résumé {target.get_type_display().lower()} : {str(exc)[:80]}',
            )
        raise

    return target


def regenerate_resume(resume: Resume, *, notify: bool = True) -> Resume:
    """Régénère le contenu (écrase les edits manuels)."""
    return generate_resume(
        resume.author,
        resume.type,
        resume=resume,
        notify=notify,
    )


def mood_chart_series(user, *, days: int = 30) -> list[dict]:
    """Série quotidienne pour le graphique d’humeur (score local moyen par jour)."""
    today = timezone.localdate()
    start = today - timedelta(days=max(days - 1, 0))
    entries = (
        EntreeJournal.objects.filter(author=user, entry_date__gte=start, entry_date__lte=today)
        .exclude(mood='')
        .order_by('entry_date')
    )
    by_day: dict[date, list[float]] = {}
    for entry in entries:
        by_day.setdefault(entry.entry_date, []).append(MOOD_SCORE.get(entry.mood, 50))

    series = []
    cursor = start
    while cursor <= today:
        scores = by_day.get(cursor)
        series.append(
            {
                'date': cursor.isoformat(),
                'label': cursor.strftime('%d/%m'),
                'score': round(sum(scores) / len(scores), 1) if scores else None,
                'count': len(scores) if scores else 0,
            }
        )
        cursor += timedelta(days=1)
    return series
