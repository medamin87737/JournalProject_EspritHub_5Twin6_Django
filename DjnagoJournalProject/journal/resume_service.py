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

try:
    import pandas as pd
except Exception:  # Module 3 tendances optionnelles
    pd = None  # type: ignore[assignment]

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
    ton: str = 'neutre',
    notify: bool = True,
) -> Resume:
    """
    Crée ou régénère un résumé + analyse (avec IA Gemini / Groq ou repli local enrichi).
    Intègre :
    - Axe 4 : Choix du ton, mémoire glissante des 7 derniers jours, citation marquante
    - Axe 5 : Mot totem du mois, moments de gratitude, sujets récurrents, comparatif
    """
    if resume_type not in dict(Resume.Type.choices):
        resume_type = Resume.Type.JOUR

    if resume is not None:
        start, end = resume.periode_debut, resume.periode_fin
        resume_type = resume.type
        ton = getattr(resume, 'ton', ton) or 'neutre'
        target = resume
    else:
        start, end = period_bounds(resume_type, ref)
        target = Resume(
            author=user,
            type=resume_type,
            periode_debut=start,
            periode_fin=end,
            ton=ton,
            statut=Resume.Statut.EN_COURS,
            source='local',
        )

    target.statut = Resume.Statut.EN_COURS
    target.erreur = ''
    target.ton = ton
    target.save()

    try:
        qs = entries_for_period(user, start, end)
        entries_list = list(qs)
        payload = analyze_emotions_from_entries(entries_list)

        # 1. Mémoire longue : rechercher le résumé précédent
        prev_resume = (
            Resume.objects.filter(author=user, periode_fin__lt=start)
            .order_by('-periode_fin')
            .first()
        )
        previous_context = ''
        if prev_resume and prev_resume.contenu:
            first_lines = [l for l in prev_resume.contenu.split('\n') if l and not l.startswith('—')][:4]
            previous_context = ' '.join(first_lines)[:350]

        # 2. Préparation du texte des entrées pour l'IA
        entries_text = '\n\n'.join([
            f"[{e.entry_date.strftime('%d/%m/%Y')}] {e.title} (Humeur: {e.get_mood_display()}) :\n{e.content}"
            for e in entries_list
        ])

        # 3. Appel de l'IA (Gemini / Groq) si configurée
        enriched = journal_ai.generer_enrichissements_resume(
            entries_text=entries_text,
            resume_type=target.get_type_display(),
            ton=ton,
            previous_context=previous_context,
            dominant_mood=payload.get('emotion_principale', ''),
        )

        # 4. Comparatif temporel
        comparatif = calculate_period_comparison(user, start, end)

        if enriched and enriched.get('recit'):
            target.contenu = enriched['recit']
            target.citation_marquante = enriched.get('citation_marquante') or ''
            target.mot_totem = enriched.get('mot_totem') or ''
            target.mot_justification = enriched.get('mot_justification') or ''
            target.moments_positifs = enriched.get('moments_positifs') or []
            target.sujets_recurrents = enriched.get('sujets_recurrents') or []
            target.source = 'ia'
        else:
            # Mode local enrichi sans clé API
            contenu_local = build_resume_contenu(qs, resume_type, start, end)
            target.contenu = contenu_local
            target.source = 'local'

            # Extraction locale de citation marquante
            citation = ''
            for e in entries_list:
                for line in (e.content or '').split('.'):
                    if any(w in line.lower() for w in ['incroyable', 'magnifique', 'heureux', 'chance', 'paix', 'important', 'promu']):
                        citation = line.strip().strip('"').strip('«').strip('»')
                        break
                if citation:
                    break
            target.citation_marquante = citation[:250]

            # Mot totem local
            top_mood = payload.get('emotion_principale') or 'calme'
            totem_tuple = MOTS_TOTEM.get(top_mood, ('Équilibre', 'Une période marquée par la nuance et le calme.'))
            target.mot_totem = totem_tuple[0]
            target.mot_justification = totem_tuple[1]

            # Moments positifs locaux (les entrées les plus positives)
            pos_entries = [e for e in entries_list if e.mood in ['rayonnant', 'heureux', 'paisible']]
            target.moments_positifs = [
                f"{e.title} ({e.entry_date.strftime('%d/%m')}) — {e.content[:100]}…"
                for e in pos_entries[:3]
            ]

            # Sujets récurrents locaux (tags fréquents)
            tags_list = []
            for e in entries_list:
                tags_list.extend([t.strip().lower() for t in (e.tags_legacy or '').split(',') if t.strip()])
            common_tags = [t for t, count in Counter(tags_list).most_common(3)]
            target.sujets_recurrents = common_tags

        target.comparatif = comparatif
        target.nb_entrees = qs.count()
        target.modifie_manuellement = False
        target.statut = Resume.Statut.TERMINE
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


def calculate_mood_trends(user, *, days: int = 30) -> dict:
    """
    Axe 1 — Détection de tendances d'humeur :
    Calcule la moyenne glissante sur 7 et 30 jours avec pandas,
    et génère une phrase de tendance en langage clair.
    """
    empty = {
        'has_data': False,
        'summary': "Pas encore assez de données d'humeur pour calculer une tendance.",
        'direction': 'neutral',
        'delta_7': 0.0,
        'rolling_7_current': None,
        'rolling_30_current': None,
        'points': [],
    }
    today = timezone.localdate()
    start = today - timedelta(days=max(days - 1, 0))
    entries = (
        EntreeJournal.objects.filter(author=user, entry_date__gte=start, entry_date__lte=today)
        .exclude(mood='')
        .order_by('entry_date')
    )
    if not entries.exists():
        return empty

    date_range = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    by_day: dict[date, list[float]] = {}
    for e in entries:
        by_day.setdefault(e.entry_date, []).append(MOOD_SCORE.get(e.mood, 50))

    # Série journalière (None si pas d'entrée ce jour-là)
    daily_scores: list[float | None] = [
        (sum(by_day[d]) / len(by_day[d])) if d in by_day else None for d in date_range
    ]

    # Interpolation linéaire simple (équivalent pandas)
    filled: list[float] = []
    last = 50.0
    for score in daily_scores:
        if score is None:
            filled.append(last)
        else:
            last = float(score)
            filled.append(last)
    # forward then back-fill leading Nones already handled via last=50 default

    def _rolling(values: list[float], window: int) -> list[float]:
        out = []
        for i in range(len(values)):
            chunk = values[max(0, i - window + 1) : i + 1]
            out.append(round(sum(chunk) / len(chunk), 1))
        return out

    if pd is not None:
        df = pd.DataFrame({'date': date_range, 'score': daily_scores})
        df_filled = df.set_index('date')['score'].interpolate(method='linear', limit_direction='both')
        rolling_7_s = df_filled.rolling(window=7, min_periods=1).mean().round(1)
        rolling_30_s = df_filled.rolling(window=30, min_periods=1).mean().round(1)
        rolling_7 = [float(x) if not pd.isna(x) else 50.0 for x in rolling_7_s.tolist()]
        rolling_30 = [float(x) if not pd.isna(x) else 50.0 for x in rolling_30_s.tolist()]
    else:
        rolling_7 = _rolling(filled, 7)
        rolling_30 = _rolling(filled, 30)

    r7_now = rolling_7[-1] if rolling_7 else 50.0
    r7_prev = rolling_7[-7] if len(rolling_7) >= 7 else rolling_7[0]
    r30_now = rolling_30[-1] if rolling_30 else 50.0
    delta_7 = round(r7_now - r7_prev, 1)

    if delta_7 >= 4.0:
        direction = 'up'
        summary = f"Votre humeur est en nette hausse sur les 7 derniers jours (+{delta_7} pts, moyenne récente : {r7_now:.0f}/100)."
    elif delta_7 <= -4.0:
        direction = 'down'
        summary = f"Votre humeur montre une baisse récente ({delta_7} pts sur 7 jours, moyenne récente : {r7_now:.0f}/100). Prenez soin de vous."
    else:
        direction = 'stable'
        summary = f"Votre humeur est stable sur les 7 derniers jours (moyenne de {r7_now:.0f}/100, tendance équilibrée)."

    points = [
        {
            'date': d.isoformat(),
            'label': d.strftime('%d/%m'),
            'score_smooth': rolling_7[i] if i < len(rolling_7) else None,
        }
        for i, d in enumerate(date_range)
    ]

    return {
        'has_data': True,
        'summary': summary,
        'direction': direction,
        'delta_7': delta_7,
        'rolling_7_current': r7_now,
        'rolling_30_current': r30_now,
        'points': points,
    }


def calculate_mood_correlations(user) -> dict:
    """
    Axe 1 — Corrélation humeur / contexte :
    Croise l'humeur avec le lieu, la catégorie et les tags avec pandas.
    """
    empty = {
        'has_enough_data': False,
        'insights': [
            "Ajoutez encore quelques entrées avec des humeurs et des tags pour débloquer les corrélations contextuelles."
        ],
        'by_category': [],
        'by_location': [],
        'by_tag': [],
    }
    entries = EntreeJournal.objects.filter(author=user).exclude(mood='')
    if entries.count() < 3:
        return empty

    records = []
    for e in entries:
        score = MOOD_SCORE.get(e.mood, 50)
        tags = [t.strip().lower() for t in (e.tags_legacy or '').split(',') if t.strip()]
        tags.extend([t.name.lower() for t in e.tags.all()])
        unique_tags = list(set(tags))
        records.append({
            'score': score,
            'categorie': e.get_categorie_display() if e.categorie else 'Autre',
            'location': (e.location or '').strip(),
            'tags': unique_tags,
        })

    def _agg(items: list[tuple[str, float]]) -> list[dict]:
        buckets: dict[str, list[float]] = {}
        for name, score in items:
            if not name:
                continue
            buckets.setdefault(name, []).append(score)
        rows = [
            {
                'name': name,
                'avg_score': round(sum(vals) / len(vals), 1),
                'count': len(vals),
            }
            for name, vals in buckets.items()
        ]
        rows.sort(key=lambda r: (-r['avg_score'], -r['count'], r['name']))
        return rows

    scores = [r['score'] for r in records]
    global_avg = round(sum(scores) / len(scores), 1) if scores else 0.0
    insights = []

    by_category = _agg([(r['categorie'], r['score']) for r in records])
    if by_category:
        best_cat = by_category[0]
        insights.append(
            f"Vous êtes particulièrement positif(ve) dans la catégorie « {best_cat['name']} » "
            f"(score moyen : {best_cat['avg_score']:.0f}/100 contre {global_avg:.0f} au global)."
        )

    by_location = _agg([(r['location'], r['score']) for r in records if r['location']])
    if by_location:
        best_loc = by_location[0]
        insights.append(
            f"Le lieu « {best_loc['name']} » est associé à votre plus haut niveau de bien-être "
            f"({best_loc['avg_score']:.0f}/100)."
        )

    tag_pairs = []
    for r in records:
        for tag in r['tags']:
            tag_pairs.append((tag, r['score']))
    by_tag = _agg(tag_pairs)
    if by_tag:
        best_tag = by_tag[0]
        insights.append(
            f"Les moments où vous parlez de #{best_tag['name']} affichent un score de bien-être moyen "
            f"de {best_tag['avg_score']:.0f}/100."
        )

    return {
        'has_enough_data': True,
        'global_avg': global_avg,
        'insights': insights,
        'by_category': by_category,
        'by_location': by_location[:5],
        'by_tag': by_tag[:8],
    }

from . import ai as journal_ai

MOTS_TOTEM = {
    'rayonnant': ('Épanouissement', 'Une période particulièrement rayonnante portée par une énergie positive et des réussites.'),
    'heureux': ('Partage', 'Des moments chaleureux de joie et de convivialité avec vos proches.'),
    'paisible': ('Sérénité', 'Une atmosphère calme et une clarté d\'esprit bienfaisante.'),
    'calme': ('Ressourcement', 'Une période douce qui vous a permis de souffler et de reprendre des forces.'),
    'difficile': ('Courage', 'Des journées exigeantes où vous avez fait preuve de persévérance face aux défis.'),
}


def calculate_period_comparison(user, start: date, end: date) -> dict:
    """Axe 5 — Résumé comparatif : cette période vs la période précédente de même durée."""
    duration = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=duration - 1)

    curr_entries = EntreeJournal.objects.filter(author=user, entry_date__gte=start, entry_date__lte=end).exclude(mood='')
    prev_entries = EntreeJournal.objects.filter(author=user, entry_date__gte=prev_start, entry_date__lte=prev_end).exclude(mood='')

    if not prev_entries.exists() or not curr_entries.exists():
        return {
            'has_comparison': False,
            'synthese': "Pas encore assez d'historique antérieur pour établir une comparaison chiffrée.",
        }

    curr_scores = [MOOD_SCORE.get(e.mood, 50) for e in curr_entries]
    prev_scores = [MOOD_SCORE.get(e.mood, 50) for e in prev_entries]

    curr_avg = round(sum(curr_scores) / len(curr_scores), 1)
    prev_avg = round(sum(prev_scores) / len(prev_scores), 1)
    delta = round(curr_avg - prev_avg, 1)

    if delta >= 4:
        synthese = f"Nette progression émotionnelle par rapport à la période précédente (+{delta} pts d'humeur : {curr_avg:.0f} vs {prev_avg:.0f}/100). Une belle dynamique s'installe."
    elif delta <= -4:
        synthese = f"Période plus chargée émotionnellement que la précédente ({delta} pts d'humeur : {curr_avg:.0f} vs {prev_avg:.0f}/100). Prenez le temps de vous écouter."
    else:
        synthese = f"Une remarquable régularité d'humeur d'une période à l'autre (moyenne équilibrée de {curr_avg:.0f} vs {prev_avg:.0f}/100)."

    return {
        'has_comparison': True,
        'current_avg': curr_avg,
        'previous_avg': prev_avg,
        'delta': delta,
        'synthese': synthese,
    }
