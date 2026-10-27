import calendar
import csv
import mimetypes
from collections import Counter
from itertools import groupby
from datetime import date, datetime, timedelta

import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import ai as journal_ai
from .safety_service import SafetyService
from . import pdf_service
from . import image_ai
from . import voice_ai
from .decorators import member_required
from .forms import (
    AlbumForm,
    EntryForm,
    PersonneForm,
    PersonneFusionForm,
    PhotoAlbumForm,
    PhotoUploadForm,
    RappelQuotidienForm,
    ReminderForm,
    ResumeEditForm,
    UnlockEntryForm,
    VisageAssignForm,
    VisageManuelForm,
)
from .image_jobs import queue_illustration
from .models import (
    Album,
    AnalyseEmotion,
    EntreeJournal,
    ImageGeneree,
    MusiqueGeneree,
    NoteVocale,
    Notification,
    Personne,
    Photo,
    Rappel,
    Reminder,
    Resume,
    VisageDetecte,
)
from . import photo_service
from . import photo_jobs
from . import resume_service
from . import music_ai
from .voice_jobs import start_for_entry

MOOD_ORDER = [choice.value for choice in EntreeJournal.Mood]
MOOD_COLORS = {
    'rayonnant': '#D20001',
    'heureux': '#F27AB8',
    'paisible': '#0212EE',
    'calme': '#7C86F5',
    'difficile': '#8A8A7A',
}
WEEKDAYS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim']
MONTHS = [
    'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
    'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre',
]
UNLOCKED_SESSION_KEY = 'unlocked_entries'


def home(request):
    return render(request, 'public/home.html')


def _user_entries(user):
    return EntreeJournal.objects.filter(author=user)


def _unlocked_ids(request):
    return set(request.session.get(UNLOCKED_SESSION_KEY, []))


def _mark_unlocked(request, entry_id):
    unlocked = _unlocked_ids(request)
    unlocked.add(str(entry_id))
    request.session[UNLOCKED_SESSION_KEY] = list(unlocked)


def _can_read_locked(request, entry):
    if not entry.est_verrouillee:
        return True
    return str(entry.pk) in _unlocked_ids(request)


def _writing_streak(user):
    dates = set(_user_entries(user).values_list('entry_date', flat=True))
    day = timezone.localdate()
    if day not in dates:
        day -= timedelta(days=1)
    streak = 0
    while day in dates:
        streak += 1
        day -= timedelta(days=1)
    return streak


def _month_calendar(user, today):
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(today.year, today.month)
    entry_dates = set(
        _user_entries(user)
        .filter(entry_date__year=today.year, entry_date__month=today.month)
        .values_list('entry_date', flat=True)
    )
    return weeks, entry_dates


def _mood_breakdown(entries):
    counts = Counter(entries.exclude(mood='').values_list('mood', flat=True))
    total = sum(counts.values())
    labels = dict(EntreeJournal.Mood.choices)
    rows, stops, cursor = [], [], 0.0
    for mood in MOOD_ORDER:
        count = counts.get(mood, 0)
        if not count:
            continue
        share = count * 100 / total
        rows.append({'key': mood, 'label': labels[mood], 'count': count, 'percent': round(share)})
        stops.append(f'{MOOD_COLORS[mood]} {cursor:.2f}% {cursor + share:.2f}%')
        cursor += share
    return rows, total, ', '.join(stops)


@member_required
def dashboard(request):
    user = request.user
    today = timezone.localdate()
    entries = _user_entries(user)
    weeks, entry_dates = _month_calendar(user, today)
    week_moods, week_mood_total, _ = _mood_breakdown(entries.filter(entry_date__gte=today - timedelta(days=6)))
    hour = timezone.localtime().hour
    year_ago = today.replace(year=today.year - 1) if today.month != 2 or today.day != 29 else date(today.year - 1, 2, 28)
    context = {
        'greeting': 'Bonjour' if 5 <= hour < 18 else 'Bonsoir',
        'recent_entries': entries[:4],
        'entries_total': entries.count(),
        'entries_this_month': len(entry_dates),
        'streak': _writing_streak(user),
        'on_this_day': entries.filter(
            entry_date__month=today.month, entry_date__day=today.day, entry_date__year__lt=today.year
        ).order_by('-photo', '-entry_date').first(),
        'year_ago_entries': entries.filter(entry_date=year_ago),
        'latest_photo': entries.exclude(photo='').first(),
        'reminders': Reminder.objects.filter(owner=user, done=False)[:4],
        'overdue_count': Reminder.objects.filter(owner=user, done=False, remind_at__lt=timezone.now()).count(),
        'week_moods': week_moods,
        'week_mood_total': week_mood_total,
        'weeks': weeks,
        'entry_dates': entry_dates,
        'month_label': f'{MONTHS[today.month - 1]} {today.year}',
        'weekday_initials': ['L', 'M', 'M', 'J', 'V', 'S', 'D'],
        'moods': EntreeJournal.Mood.choices,
        'categories': EntreeJournal.Categorie.choices,
        'prompt_du_jour': _prompt_du_jour(request),
        'ai_ready': journal_ai.llm_configured(),
    }
    return render(request, 'front/dashboard.html', context)


def _prompt_du_jour(request):
    """Cache le prompt Gemini une fois par jour et par utilisateur (session)."""
    today = timezone.localdate().isoformat()
    cache_key = f'prompt_du_jour:{today}'
    cached = request.session.get(cache_key)
    if cached:
        return cached
    if not journal_ai.llm_configured():
        return None
    try:
        prompt = journal_ai.prompt_du_jour(request.user, timezone.localdate())
    except journal_ai.AIUnavailable:
        return None
    request.session[cache_key] = prompt
    return prompt


def _json_body(request):
    try:
        return json.loads(request.body.decode() or '{}')
    except json.JSONDecodeError:
        return {}


def _ai_json(view):
    """Enveloppe JSON : erreurs IA → 503 avec message clair (jamais de faux résultat)."""

    def wrapper(request, *args, **kwargs):
        if not journal_ai.llm_configured():
            return JsonResponse(
                {
                    'ok': False,
                    'error': (
                        'Clé LLM manquante. Groq 100% gratuit (sans CB) : '
                        'https://console.groq.com/keys'
                    ),
                },
                status=503,
            )
        try:
            return view(request, *args, **kwargs)
        except journal_ai.AIUnavailable as exc:
            return JsonResponse({'ok': False, 'error': str(exc)}, status=503)

    return wrapper


@member_required
def entry_list(request):
    all_entries = _user_entries(request.user)
    entries = all_entries
    q = request.GET.get('q', '').strip()
    mood = request.GET.get('humeur', '')
    categorie = request.GET.get('categorie', '')
    month = request.GET.get('mois', '')
    day = request.GET.get('jour', '')
    media = request.GET.get('media', '')
    order = request.GET.get('tri', 'recent')

    if q:
        entries = entries.filter(
            Q(title__icontains=q)
            | Q(content__icontains=q)
            | Q(location__icontains=q)
            | Q(tags_legacy__icontains=q)
            | Q(tags__name__icontains=q)
        ).distinct()
    if mood in MOOD_ORDER:
        entries = entries.filter(mood=mood)
    if categorie in EntreeJournal.Categorie.values:
        entries = entries.filter(categorie=categorie)
    if month:
        try:
            parsed = datetime.strptime(month, '%Y-%m')
            entries = entries.filter(entry_date__year=parsed.year, entry_date__month=parsed.month)
        except ValueError:
            month = ''
    if day:
        try:
            entries = entries.filter(entry_date=date.fromisoformat(day))
        except ValueError:
            day = ''
    if media == 'photo':
        entries = entries.exclude(photo='')
    elif media == 'audio':
        entries = entries.exclude(audio='')
    elif media == 'texte':
        entries = entries.filter(photo='', audio='')
    elif media == 'verrouille':
        entries = entries.filter(est_verrouillee=True)
    if order == 'ancien':
        entries = entries.order_by('entry_date', 'created_at')

    page_obj = Paginator(entries, 10).get_page(request.GET.get('page'))
    page_ids = [e.pk for e in page_obj.object_list]
    illu_entry_ids = {
        str(eid)
        for eid in ImageGeneree.objects.filter(
            entree_id__in=page_ids,
            statut=ImageGeneree.Statut.TERMINEE,
        )
        .exclude(image='')
        .values_list('entree_id', flat=True)
    }
    for entry in page_obj.object_list:
        entry.has_illustration = str(entry.pk) in illu_entry_ids
    month_options = [
        {'value': d.strftime('%Y-%m'), 'label': f'{MONTHS[d.month - 1].capitalize()} {d.year}'}
        for d in sorted({d.replace(day=1) for d in all_entries.values_list('entry_date', flat=True)}, reverse=True)
    ]
    context = {
        'page_obj': page_obj,
        'filters': {
            'q': q,
            'humeur': mood,
            'categorie': categorie,
            'mois': month,
            'jour': day,
            'media': media,
            'tri': order,
        },
        'has_filters': any([q, mood, categorie, month, day, media]),
        'month_options': month_options,
        'moods': EntreeJournal.Mood.choices,
        'categories': EntreeJournal.Categorie.choices,
        'total_count': all_entries.count(),
        'month_names': MONTHS,
    }
    return render(request, 'front/entry_list.html', context)


@member_required
def calendar_view(request):
    today = timezone.localdate()
    try:
        year = int(request.GET.get('annee', today.year))
        month = int(request.GET.get('mois', today.month))
        focus = date(year, month, 1)
    except (TypeError, ValueError):
        focus = today.replace(day=1)
        year, month = focus.year, focus.month
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)
    entry_dates = set(
        _user_entries(request.user)
        .filter(entry_date__year=year, entry_date__month=month)
        .values_list('entry_date', flat=True)
    )
    prev_month = (focus - timedelta(days=1)).replace(day=1)
    next_month = (focus + timedelta(days=32)).replace(day=1)
    context = {
        'weeks': weeks,
        'entry_dates': entry_dates,
        'month_label': f'{MONTHS[month - 1]} {year}',
        'focus': focus,
        'today': today,
        'prev': prev_month,
        'next': next_month,
        'weekday_initials': ['L', 'M', 'M', 'J', 'V', 'S', 'D'],
        'day_entries': _user_entries(request.user).filter(
            entry_date__year=year, entry_date__month=month
        )[:30],
    }
    return render(request, 'front/calendar.html', context)


@member_required
def year_ago(request):
    today = timezone.localdate()
    try:
        target = today.replace(year=today.year - 1)
    except ValueError:
        target = date(today.year - 1, 2, 28)
    entries = _user_entries(request.user).filter(
        entry_date__month=target.month, entry_date__day=target.day, entry_date__year__lt=today.year
    )
    return render(
        request,
        'front/year_ago.html',
        {'entries': entries, 'target': target, 'today': today},
    )


@member_required
def entry_detail(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if not _can_read_locked(request, entry):
        form = UnlockEntryForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            if entry.check_pin(form.cleaned_data['pin']):
                _mark_unlocked(request, entry.pk)
                messages.success(request, 'Entrée déverrouillée pour cette session.')
                return redirect(entry)
            form.add_error('pin', 'Code PIN incorrect.')
        return render(request, 'front/entry_unlock.html', {'entry': entry, 'form': form})

    entries = _user_entries(request.user)
    newer = entries.filter(
        Q(entry_date__gt=entry.entry_date) | Q(entry_date=entry.entry_date, created_at__gt=entry.created_at)
    ).order_by('entry_date', 'created_at').first()
    older = entries.filter(
        Q(entry_date__lt=entry.entry_date) | Q(entry_date=entry.entry_date, created_at__lt=entry.created_at)
    ).first()
    similar = []
    if journal_ai.gemini_configured() and (entry.content or entry.title):
        try:
            similar = journal_ai.entrees_similaires(entry, limit=4)
        except journal_ai.AIUnavailable:
            similar = []
    try:
        note_vocale = entry.note_vocale
    except (NoteVocale.DoesNotExist, AttributeError):
        note_vocale = None
    if entry.audio and not note_vocale:
        from .voice_jobs import start_for_entry
        note_vocale = start_for_entry(entry)
    illustrations = list(entry.illustrations.all()[:12])
    principale = next((i for i in illustrations if i.est_principale and i.statut == ImageGeneree.Statut.TERMINEE), None)
    if principale is None:
        principale = next((i for i in illustrations if i.statut == ImageGeneree.Statut.TERMINEE and i.image), None)
    mood_style = image_ai.suggest_style(mood=entry.mood, title=entry.title, content=entry.content)
    note_speakers = _enrich_diarisation(note_vocale) if note_vocale else []
    personnes = []
    taggable_users = []
    if note_vocale:
        from django.contrib.auth import get_user_model

        User = get_user_model()
        personnes = list(Personne.objects.filter(author=request.user).select_related('compte')[:40])
        taggable_users = list(
            User.objects.filter(is_active=True).exclude(pk=request.user.pk).order_by('username')[:40]
        )
    return render(
        request,
        'front/entry_detail.html',
        {
            'entry': entry,
            'newer': newer,
            'older': older,
            'similar': similar,
            'ai_ready': journal_ai.llm_configured(),
            'note_vocale': note_vocale,
            'note_speakers': note_speakers,
            'personnes': personnes,
            'taggable_users': taggable_users,
            'voice_keys': {
                'groq': voice_ai.groq_stt_configured(),
                'hf': voice_ai.hf_configured(),
                'assembly': voice_ai.assemblyai_configured(),
                'hume': voice_ai.hume_configured(),
                'gemini': journal_ai.llm_configured(),
                'ready': voice_ai.transcription_ready(),
            },
            'illustrations': illustrations,
            'illustration_principale': principale,
            'illustration_styles': ImageGeneree.Style.choices,
            'suggested_style': mood_style,
            'illu_quota_left': image_ai.quota_remaining(request.user),
            'illu_quota_max': image_ai.monthly_quota_limit(),
            'musiques': list(entry.musiques.all()[:8]),
            'musique_styles': MusiqueGeneree.Style.choices,
            'music_quota_left': music_ai.quota_remaining(request.user),
            'music_quota_max': music_ai.monthly_quota_limit(),
            'music_hf': music_ai.hf_configured(),
            'image_ready': image_ai.image_gen_ready(),
        },
    )


def _save_embedding_best_effort(entry):
    if not journal_ai.gemini_configured():
        return
    if not (entry.title or entry.content):
        return
    try:
        journal_ai.update_entry_embedding(entry)
    except journal_ai.AIUnavailable:
        pass


@member_required
def entry_create(request):
    initial = {}
    if request.GET.get('title'):
        initial['title'] = request.GET['title']
    if request.GET.get('humeur') in MOOD_ORDER:
        initial['mood'] = request.GET['humeur']
    if request.GET.get('mood') in MOOD_ORDER:
        initial['mood'] = request.GET['mood']
    if request.GET.get('categorie') in EntreeJournal.Categorie.values:
        initial['categorie'] = request.GET['categorie']
    if request.GET.get('prompt'):
        initial['content'] = request.GET.get('prompt')
    if request.GET.get('content'):
        initial['content'] = request.GET.get('content')
    if request.GET.get('tags'):
        initial['tags_input'] = request.GET.get('tags')
    form = EntryForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        entry = form.save(commit=False)
        entry.author = request.user
        entry.save()
        form._apply_tags(entry)
        _save_embedding_best_effort(entry)
        if entry.audio:
            start_for_entry(entry)
            if voice_ai.transcription_ready():
                messages.info(request, 'Transcription de la note vocale lancée en arrière-plan (Groq / AssemblyAI).')
            else:
                messages.warning(
                    request,
                    'Audio enregistré, mais aucune API de transcription. Ajoutez GROQ_API_KEY : https://console.groq.com/keys',
                )
        messages.success(request, 'Votre entrée a été enregistrée dans votre journal privé.')
        return redirect(entry)
    return render(
        request,
        'front/entry_form.html',
        {
            'form': form,
            'is_edit': False,
            'ai_ready': journal_ai.llm_configured(),
            'voice_ready': voice_ai.transcription_ready(),
        },
    )


@member_required
def entry_update(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if entry.est_verrouillee and not _can_read_locked(request, entry):
        messages.warning(request, 'Déverrouillez d’abord cette entrée pour la modifier.')
        return redirect(entry)
    form = EntryForm(request.POST or None, request.FILES or None, instance=entry)
    had_audio = bool(entry.audio)
    if request.method == 'POST' and form.is_valid():
        entry = form.save()
        _save_embedding_best_effort(entry)
        if entry.audio and voice_ai.transcription_ready() and (
            not had_audio or form.cleaned_data.get('audio')
        ):
            start_for_entry(entry, force=True)
            messages.info(request, 'Retranscription de la note vocale lancée en arrière-plan.')
        messages.success(request, 'Les modifications ont été enregistrées.')
        return redirect(entry)
    return render(
        request,
        'front/entry_form.html',
        {
            'form': form,
            'is_edit': True,
            'entry': entry,
            'ai_ready': journal_ai.llm_configured(),
            'voice_ready': voice_ai.transcription_ready(),
        },
    )


@member_required
def entry_delete(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if request.method == 'POST':
        title = entry.title
        entry.delete()
        messages.success(request, f'L’entrée « {title} » a été supprimée.')
        return redirect('journal:entry_list')
    return render(request, 'front/entry_confirm_delete.html', {'entry': entry})


@member_required
def entry_media(request, pk, kind):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if entry.est_verrouillee and not _can_read_locked(request, entry):
        raise Http404
    field = {'photo': entry.photo, 'audio': entry.audio}.get(kind)
    if not field:
        raise Http404
    try:
        handle = field.open('rb')
    except FileNotFoundError:
        raise Http404
    header = handle.read(32)
    handle.seek(0)
    from .safe_storage import sniff_content_type
    content_type = sniff_content_type(field.name, header)
    response = FileResponse(handle, content_type=content_type)
    response['Cache-Control'] = 'private, max-age=3600'
    return response


@member_required
def memories(request):
    today = timezone.localdate()
    entries = _user_entries(request.user)
    photos = entries.exclude(photo='')
    featured = (
        photos.filter(entry_date__month=today.month, entry_date__day=today.day, entry_date__year__lt=today.year).first()
        or photos.first()
    )
    page_obj = Paginator(photos, 12).get_page(request.GET.get('page'))
    place_counts = Counter(entries.exclude(location='').values_list('location', flat=True))
    places = [
        {'location': name, 'total': total}
        for name, total in sorted(place_counts.items(), key=lambda item: (-item[1], item[0]))[:8]
    ]
    context = {
        'featured': featured,
        'featured_is_anniversary': bool(
            featured
            and featured.entry_date.year < today.year
            and (featured.entry_date.month, featured.entry_date.day) == (today.month, today.day)
        ),
        'page_obj': page_obj,
        'places': places,
        'voice_entries': entries.exclude(audio='')[:6],
        'photo_count': photos.count(),
    }
    return render(request, 'front/memories.html', context)


PERIODS = {'30': 30, '90': 90, '365': 365, 'tout': None}


@member_required
def insights(request):
    period = request.GET.get('periode', '90')
    if period not in PERIODS:
        period = '90'
    entries = _user_entries(request.user)
    if PERIODS[period]:
        entries = entries.filter(entry_date__gte=timezone.localdate() - timedelta(days=PERIODS[period] - 1))

    mood_rows, mood_total, mood_gradient = _mood_breakdown(entries)
    weekday_counts = [0] * 7
    tags, places = Counter(), Counter()
    words = 0
    for entry in entries:
        weekday_counts[entry.entry_date.weekday()] += 1
        tags.update(tag.lower() for tag in entry.tag_list)
        if entry.location:
            places[entry.location] += 1
        words += entry.word_count
    peak = max(weekday_counts) or 1
    weekday_bars = [
        {'label': WEEKDAYS[i], 'count': c, 'height': round(c * 100 / peak)} for i, c in enumerate(weekday_counts)
    ]
    context = {
        'period': period,
        'periods': [('30', '30 jours'), ('90', '3 mois'), ('365', '12 mois'), ('tout', 'Depuis le début')],
        'total': entries.count(),
        'words': words,
        'voice_notes': entries.exclude(audio='').count(),
        'photos': entries.exclude(photo='').count(),
        'mood_rows': mood_rows,
        'mood_total': mood_total,
        'mood_gradient': mood_gradient,
        'mood_colors': MOOD_COLORS,
        'weekday_bars': weekday_bars,
        'top_tags': tags.most_common(10),
        'top_places': places.most_common(5),
    }
    return render(request, 'front/insights.html', context)


@member_required
def reminder_list(request):
    reminders = Reminder.objects.filter(owner=request.user)
    form = ReminderForm(request.POST or None) if request.POST.get('form') != 'quotidien' else ReminderForm()
    rappel, _ = Rappel.objects.get_or_create(owner=request.user)
    quotidien_form = RappelQuotidienForm(
        request.POST if request.POST.get('form') == 'quotidien' else None,
        instance=rappel,
    )

    if request.method == 'POST' and request.POST.get('form') == 'quotidien':
        if quotidien_form.is_valid():
            quotidien_form.save()
            messages.success(request, 'Rappel quotidien enregistré.')
            return redirect('journal:reminders')
    elif request.method == 'POST' and form.is_valid():
        reminder = form.save(commit=False)
        reminder.owner = request.user
        reminder.save()
        messages.success(request, 'Rappel ponctuel ajouté.')
        return redirect('journal:reminders')

    context = {
        'form': form,
        'quotidien_form': quotidien_form,
        'rappel': rappel,
        'pending': reminders.filter(done=False),
        'completed': reminders.filter(done=True).order_by('-remind_at')[:10],
        'now': timezone.now(),
    }
    return render(request, 'front/reminders.html', context)


@member_required
def reminder_update(request, pk):
    reminder = get_object_or_404(Reminder, pk=pk, owner=request.user)
    form = ReminderForm(request.POST or None, instance=reminder)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Rappel mis à jour.')
        return redirect('journal:reminders')
    return render(request, 'front/reminder_form.html', {'form': form, 'reminder': reminder})


@member_required
@require_POST
def reminder_toggle(request, pk):
    reminder = get_object_or_404(Reminder, pk=pk, owner=request.user)
    reminder.done = not reminder.done
    reminder.save(update_fields=['done'])
    messages.success(request, 'Rappel marqué comme terminé.' if reminder.done else 'Rappel réactivé.')
    next_url = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('journal:reminders')


@member_required
@require_POST
def reminder_delete(request, pk):
    reminder = get_object_or_404(Reminder, pk=pk, owner=request.user)
    reminder.delete()
    messages.success(request, 'Rappel supprimé.')
    return redirect('journal:reminders')


@member_required
def notification_center(request):
    notifications = Notification.objects.filter(recipient=request.user)
    page_obj = Paginator(notifications, 20).get_page(request.GET.get('page'))
    return render(
        request,
        'front/notifications.html',
        {
            'page_obj': page_obj,
            'unread_count': notifications.filter(lue=False).count(),
        },
    )


@member_required
@require_POST
def notification_mark_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.lue = True
    notif.save(update_fields=['lue'])
    return redirect('journal:notifications')


@member_required
@require_POST
def notification_mark_all_read(request):
    Notification.objects.filter(recipient=request.user, lue=False).update(lue=True)
    messages.success(request, 'Toutes les notifications sont marquées comme lues.')
    return redirect('journal:notifications')


@member_required
def export_entries(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="esprithub-journal.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Date', 'Titre', 'Humeur', 'Catégorie', 'Lieu', 'Tags', 'Texte', 'Verrouillée', 'Photo', 'Note vocale'])
    for entry in _user_entries(request.user):
        writer.writerow([
            entry.entry_date.isoformat(),
            entry.title,
            entry.get_mood_display(),
            entry.get_categorie_display(),
            entry.location,
            ', '.join(entry.tag_list),
            entry.content if not entry.est_verrouillee else '[verrouillée]',
            'oui' if entry.est_verrouillee else 'non',
            'oui' if entry.photo else 'non',
            'oui' if entry.audio else 'non',
        ])
    return response


@member_required
@require_POST
@_ai_json
def ai_aide_ecriture(request):
    body = _json_body(request)
    pistes = journal_ai.aide_ecriture(
        title=body.get('title', ''),
        mood=body.get('mood', ''),
        entry_date=body.get('entry_date', ''),
        content=body.get('content', ''),
    )
    return JsonResponse({'ok': True, 'pistes': pistes})


@member_required
@require_POST
@_ai_json
def ai_auto_tags(request):
    body = _json_body(request)
    tags = journal_ai.auto_tags(title=body.get('title', ''), content=body.get('content', ''))
    return JsonResponse({'ok': True, 'tags': tags})


@member_required
@require_POST
@_ai_json
def ai_detect_mood(request):
    body = _json_body(request)
    result = journal_ai.detecter_humeur(title=body.get('title', ''), content=body.get('content', ''))
    return JsonResponse({'ok': True, **result})


@member_required
@require_POST
@_ai_json
def ai_refresh_prompt(request):
    today = timezone.localdate().isoformat()
    cache_key = f'prompt_du_jour:{today}'
    request.session.pop(cache_key, None)
    prompt = journal_ai.prompt_du_jour(request.user, timezone.localdate())
    request.session[cache_key] = prompt
    return JsonResponse({'ok': True, 'prompt': prompt})


@member_required
@require_POST
def ai_transcribe_audio(request):
    """
    Transcription immédiate d’un fichier audio (formulaire) → remplit le champ Contenu.
    Utilise Groq Whisper / AssemblyAI (gratuit).
    """
    if not voice_ai.transcription_ready():
        return JsonResponse(
            {
                'ok': False,
                'error': 'Aucune API transcription. GROQ_API_KEY : https://console.groq.com/keys',
            },
            status=503,
        )
    upload = request.FILES.get('audio') or request.FILES.get('file')
    if not upload:
        return JsonResponse({'ok': False, 'error': 'Aucun fichier audio reçu.'}, status=400)

    import tempfile
    from pathlib import Path

    suffix = Path(getattr(upload, 'name', '') or 'note.webm').suffix or '.webm'
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            for chunk in upload.chunks():
                tmp.write(chunk)
            tmp_path = Path(tmp.name)
        try:
            result = voice_ai.transcribe_best_effort(tmp_path)
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
    except journal_ai.AIUnavailable as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=503)
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': f'Transcription impossible : {exc}'}, status=500)

    text = (result.get('text') or '').strip()
    if not text:
        return JsonResponse(
            {'ok': False, 'error': 'Aucune parole détectée. Réessayez en parlant plus clairement.'},
            status=422,
        )
    # Nettoyage léger si LLM dispo (sinon texte Whisper brut complet)
    cleaned = text
    if journal_ai.llm_configured():
        try:
            cleaned = voice_ai.nettoyer_transcription(text, result.get('language') or '')
        except journal_ai.AIUnavailable:
            cleaned = text
    return JsonResponse(
        {
            'ok': True,
            'text': cleaned or text,
            'text_brut': text,
            'language': result.get('language') or '',
            'source': result.get('source') or '',
        }
    )


def _speaker_group_key(segment: dict, index: int) -> str:
    """Clé de regroupement : même personne / même nom = une seule carte."""
    pid = str(segment.get('personne_id') or '').strip()
    if pid:
        return f'p:{pid}'
    name = (segment.get('speaker') or segment.get('display_name') or '').strip().lower()
    if name and not name.startswith('locuteur') and not name.startswith('speaker'):
        return f'n:{name}'
    spk = str(segment.get('speaker_id') or segment.get('speaker') or index).strip().lower()
    return f's:{spk}'


def _enrich_diarisation(note: NoteVocale):
    """Ajoute photo / compte, et combine les passages du même locuteur."""
    raw = list(note.diarisation or [])
    if not raw:
        text = (note.transcription_corrigee or note.transcription_brute or '').strip()
        if text:
            raw = [{'speaker': 'Locuteur 1', 'text': text, 'start': 0, 'end': 0}]
    ids = [str(u.get('personne_id')) for u in raw if isinstance(u, dict) and u.get('personne_id')]
    personnes = {}
    if ids:
        for p in Personne.objects.filter(pk__in=ids).select_related('compte'):
            personnes[str(p.pk)] = p

    enriched = []
    for i, u in enumerate(raw):
        if not isinstance(u, dict):
            continue
        item = dict(u)
        item['index'] = i
        pid = str(item.get('personne_id') or '')
        p = personnes.get(pid)
        if p:
            item['speaker'] = p.nom or item.get('speaker') or f'Locuteur {i + 1}'
            item['display_name'] = p.nom or item.get('speaker') or f'Locuteur {i + 1}'
            item['personne_id'] = str(p.pk)
            bust = int(p.updated_at.timestamp()) if p.updated_at else 0
            item['photo_url'] = (
                f"{reverse('journal:personne_media', args=[p.pk])}?v={bust}" if p.photo else ''
            )
            if p.compte_id:
                item['compte_id'] = str(p.compte_id)
                item['compte_label'] = p.compte.get_username()
            else:
                item['compte_id'] = ''
                item['compte_label'] = ''
        else:
            item['display_name'] = item.get('speaker') or f'Locuteur {i + 1}'
            item['photo_url'] = item.get('photo_url') or ''
            item['compte_id'] = item.get('compte_id') or ''
            item['compte_label'] = item.get('compte_label') or ''
        enriched.append(item)

    groups = {}
    order = []
    for item in enriched:
        key = _speaker_group_key(item, item['index'])
        if key not in groups:
            groups[key] = {
                **item,
                'indices': [item['index']],
                'texts': [item.get('text') or ''],
            }
            order.append(key)
        else:
            g = groups[key]
            g['indices'].append(item['index'])
            if item.get('text'):
                g['texts'].append(item['text'])
            if item.get('photo_url') and not g.get('photo_url'):
                g['photo_url'] = item['photo_url']
            if item.get('personne_id') and not g.get('personne_id'):
                g['personne_id'] = item['personne_id']
                g['display_name'] = item.get('display_name') or g['display_name']
                g['compte_id'] = item.get('compte_id') or g.get('compte_id') or ''
                g['compte_label'] = item.get('compte_label') or g.get('compte_label') or ''

    out = []
    for key in order:
        g = groups[key]
        texts = [t.strip() for t in g.pop('texts', []) if (t or '').strip()]
        g['text'] = '\n\n'.join(texts)
        g['passages'] = len(g['indices'])
        g['index'] = g['indices'][0]
        out.append(g)
    return out


def _note_payload(note: NoteVocale):
    sentiment = voice_ai.normalize_sentiment(note.sentiment_voix or {})
    return {
        'id': str(note.pk),
        'statut': note.statut,
        'statut_label': note.get_statut_display(),
        'langue': note.langue_detectee,
        'langue_label': note.get_langue_detectee_display() if note.langue_detectee else '',
        'transcription_brute': note.transcription_brute,
        'transcription_corrigee': note.transcription_corrigee,
        'resume': note.resume,
        'diarisation': note.diarisation or [],
        'sentiment_voix': sentiment,
        'erreur': note.erreur,
        'est_prete': note.est_prete,
    }


@member_required
def note_vocale_status(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    try:
        note = entry.note_vocale
    except NoteVocale.DoesNotExist:
        return JsonResponse({'ok': True, 'note': None})
    return JsonResponse({'ok': True, 'note': _note_payload(note)})


@member_required
@require_POST
def note_vocale_retranscribe(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if not entry.audio:
        return JsonResponse({'ok': False, 'error': 'Aucun audio sur cette entrée.'}, status=400)
    if not voice_ai.transcription_ready():
        return JsonResponse(
            {
                'ok': False,
                'error': 'Aucune API transcription. GROQ_API_KEY gratuite : https://console.groq.com/keys',
            },
            status=503,
        )
    note = start_for_entry(entry, force=True)
    return JsonResponse({'ok': True, 'note': _note_payload(note)})


@member_required
@require_POST
def note_vocale_save_text(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    try:
        note = entry.note_vocale
    except NoteVocale.DoesNotExist:
        return JsonResponse({'ok': False, 'error': 'Pas de note vocale.'}, status=404)
    body = _json_body(request)
    texte = (body.get('transcription_corrigee') or '').strip()
    if not texte:
        return JsonResponse({'ok': False, 'error': 'Texte vide.'}, status=400)
    note.transcription_corrigee = texte
    note.statut = NoteVocale.Statut.TERMINEE
    note.erreur = ''
    note.save(update_fields=['transcription_corrigee', 'statut', 'erreur', 'updated_at'])
    apply_to_entry = body.get('apply_to_entry', True)
    if apply_to_entry:
        try:
            fused = voice_ai.fusionner_texte_entree(entry.content, texte)
        except Exception:
            fused = texte if not entry.content else f'{entry.content.strip()}\n\n{texte}'
        EntreeJournal.objects.filter(pk=entry.pk).update(content=fused)
    return JsonResponse({'ok': True, 'note': _note_payload(note)})


@member_required
@require_POST
def note_vocale_speaker_update(request, pk):
    """Renommer un locuteur, photo, lier une Personne / un compte."""
    from django.contrib.auth import get_user_model

    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    try:
        note = entry.note_vocale
    except NoteVocale.DoesNotExist:
        return JsonResponse({'ok': False, 'error': 'Pas de note vocale.'}, status=404)

    diar = list(note.diarisation or [])
    if not diar:
        text = (note.transcription_corrigee or note.transcription_brute or '').strip()
        diar = [{'speaker': 'Locuteur 1', 'text': text, 'start': 0, 'end': 0}]
    indices = []
    raw_indices = (request.POST.get('indices') or '').strip()
    if raw_indices:
        for part in raw_indices.split(','):
            part = part.strip()
            if not part:
                continue
            try:
                indices.append(int(part))
            except ValueError:
                pass
    if not indices:
        try:
            indices = [int(request.POST.get('index', -1))]
        except (TypeError, ValueError):
            indices = [-1]
    indices = [i for i in indices if 0 <= i < len(diar)]
    if not indices:
        return JsonResponse({'ok': False, 'error': 'Locuteur introuvable.'}, status=400)

    name = (request.POST.get('name') or '').strip()[:120]
    personne_id = (request.POST.get('personne_id') or '').strip()
    compte_id = (request.POST.get('compte_id') or '').strip()
    photo = request.FILES.get('photo')

    personne = None
    if personne_id:
        personne = get_object_or_404(Personne, pk=personne_id, author=request.user)
    elif name:
        personne = Personne.objects.filter(author=request.user, nom__iexact=name).first()
        if not personne:
            personne = Personne(author=request.user, nom=name)
            personne.save()

    if personne:
        if name and personne.nom != name:
            personne.nom = name
        if compte_id:
            User = get_user_model()
            compte = get_object_or_404(User, pk=compte_id, is_active=True)
            if str(compte.pk) == str(request.user.pk):
                return JsonResponse({'ok': False, 'error': 'Choisissez un autre compte que le vôtre.'}, status=400)
            personne.compte = compte
        elif 'compte_id' in request.POST and not compte_id:
            personne.compte = None
        try:
            personne.save()
        except Exception as exc:
            return JsonResponse({'ok': False, 'error': f'Enregistrement impossible : {exc}'}, status=500)

        if photo:
            import uuid

            from django.core.files.base import ContentFile

            safe_name = f'{uuid.uuid4().hex}.pic'
            try:
                data = photo.read()
                personne.photo.save(safe_name, ContentFile(data), save=True)
            except OSError as exc:
                return JsonResponse(
                    {
                        'ok': False,
                        'error': f'Impossible d’enregistrer la photo. Détail : {exc}',
                    },
                    status=503,
                )
            except Exception as exc:
                return JsonResponse({'ok': False, 'error': f'Photo non enregistrée : {exc}'}, status=500)

        for i in indices:
            diar[i]['personne_id'] = str(personne.pk)
            diar[i]['speaker'] = personne.nom
    elif name:
        for i in indices:
            diar[i]['speaker'] = name

    note.diarisation = diar
    note.save(update_fields=['diarisation', 'updated_at'])
    return JsonResponse({'ok': True, 'note': _note_payload(note)})


@member_required
@require_POST
def note_vocale_speaker_tag(request, pk):
    """Envoie le passage du locuteur en notification sur le compte lié."""
    from .services import NotificationService

    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    try:
        note = entry.note_vocale
    except NoteVocale.DoesNotExist:
        return JsonResponse({'ok': False, 'error': 'Pas de note vocale.'}, status=404)

    body = _json_body(request)
    diar = list(note.diarisation or [])
    indices = []
    for part in body.get('indices') or []:
        try:
            indices.append(int(part))
        except (TypeError, ValueError):
            pass
    if not indices:
        try:
            indices = [int(body.get('index', -1))]
        except (TypeError, ValueError):
            indices = [-1]
    indices = [i for i in indices if 0 <= i < len(diar)]
    if not indices:
        return JsonResponse({'ok': False, 'error': 'Locuteur introuvable.'}, status=400)

    item = diar[indices[0]]
    pid = item.get('personne_id')
    if not pid:
        return JsonResponse(
            {'ok': False, 'error': 'Associez d’abord une personne / un compte à ce locuteur.'},
            status=400,
        )
    personne = get_object_or_404(Personne, pk=pid, author=request.user)
    if not personne.compte_id:
        return JsonResponse(
            {'ok': False, 'error': 'Cette personne n’a pas de compte EspritHub lié.'},
            status=400,
        )
    parts = [(diar[i].get('text') or '').strip() for i in indices]
    excerpt = '\n'.join(p for p in parts if p)
    if len(excerpt) > 280:
        excerpt = excerpt[:277] + '…'
    who = request.user.get_full_name() or request.user.username
    msg = f'{who} vous a tagué dans « {entry.title} » : {excerpt or "(passage vocal)"}'
    NotificationService.envoyer(personne.compte, Notification.Type.VOCALE, msg)
    return JsonResponse({'ok': True, 'sent_to': personne.compte.get_username()})


def _illu_payload(illu: ImageGeneree, request=None):
    url = ''
    if illu.image and illu.statut == ImageGeneree.Statut.TERMINEE:
        url = reverse('journal:illustration_media', args=[illu.pk])
    return {
        'id': str(illu.pk),
        'prompt': illu.prompt,
        'style': illu.style,
        'style_label': illu.get_style_display(),
        'statut': illu.statut,
        'statut_label': illu.get_statut_display(),
        'erreur': illu.erreur,
        'est_principale': illu.est_principale,
        'source': illu.source,
        'url': url,
        'created_at': illu.created_at.isoformat() if illu.created_at else '',
    }


@member_required
def illustrations_gallery(request):
    qs = ImageGeneree.objects.filter(
        entree__author=request.user,
        statut=ImageGeneree.Statut.TERMINEE,
    ).select_related('entree').exclude(image='')
    page_obj = Paginator(qs, 24).get_page(request.GET.get('page'))
    return render(
        request,
        'front/illustrations.html',
        {
            'page_obj': page_obj,
            'quota_left': image_ai.quota_remaining(request.user),
            'quota_max': image_ai.monthly_quota_limit(),
        },
    )


def _illu_content_type(illu: ImageGeneree) -> str:
    name = (getattr(illu.image, 'name', '') or '').lower()
    if name.endswith('.webp'):
        return 'image/webp'
    if name.endswith('.jpg') or name.endswith('.jpeg'):
        return 'image/jpeg'
    return 'image/png'


@member_required
def illustration_media(request, pk):
    illu = get_object_or_404(ImageGeneree, pk=pk, entree__author=request.user)
    if not illu.image:
        raise Http404
    try:
        return FileResponse(illu.image.open('rb'), content_type=_illu_content_type(illu))
    except FileNotFoundError as exc:
        raise Http404 from exc


@member_required
@require_POST
def illustration_suggest_style(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    data = image_ai.suggest_style(mood=entry.mood, title=entry.title, content=entry.content)
    return JsonResponse({'ok': True, **data})


@member_required
@require_POST
def illustration_build_prompt(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    body = _json_body(request)
    style = body.get('style') or image_ai.MOOD_TO_STYLE.get(entry.mood) or ImageGeneree.Style.ILLUSTRATION
    if style not in dict(ImageGeneree.Style.choices):
        style = ImageGeneree.Style.ILLUSTRATION
    try:
        prompt = image_ai.build_prompt_from_entry(
            title=entry.title,
            content=entry.content,
            mood=entry.mood,
            tags=entry.tag_list,
            style=style,
        )
    except journal_ai.AIUnavailable as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=503)
    return JsonResponse({'ok': True, 'prompt': prompt, 'style': style})


@member_required
@require_POST
def illustration_generate(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if image_ai.quota_remaining(request.user) <= 0:
        return JsonResponse(
            {
                'ok': False,
                'error': f'Quota mensuel atteint ({image_ai.monthly_quota_limit()} illustrations).',
            },
            status=429,
        )
    body = _json_body(request)
    style = body.get('style') or ImageGeneree.Style.ILLUSTRATION
    if style not in dict(ImageGeneree.Style.choices):
        style = ImageGeneree.Style.ILLUSTRATION
    prompt = (body.get('prompt') or '').strip()
    if not prompt:
        try:
            prompt = image_ai.build_prompt_from_entry(
                title=entry.title,
                content=entry.content,
                mood=entry.mood,
                tags=entry.tag_list,
                style=style,
            )
        except journal_ai.AIUnavailable as exc:
            return JsonResponse({'ok': False, 'error': str(exc)}, status=503)
        if not prompt:
            return JsonResponse(
                {'ok': False, 'error': 'Écrivez un prompt ou remplissez le titre / contenu de l’entrée.'},
                status=400,
            )

    illu = ImageGeneree.objects.create(
        entree=entry,
        prompt=prompt,
        style=style,
        statut=ImageGeneree.Statut.EN_ATTENTE,
    )
    queue_illustration(str(illu.pk))
    return JsonResponse(
        {
            'ok': True,
            'illustration': _illu_payload(illu, request),
            'quota_left': image_ai.quota_remaining(request.user),
        }
    )


@member_required
def illustration_status(request, pk):
    illu = get_object_or_404(ImageGeneree, pk=pk, entree__author=request.user)
    return JsonResponse({'ok': True, 'illustration': _illu_payload(illu, request)})


@member_required
@require_POST
def illustration_set_main(request, pk):
    illu = get_object_or_404(ImageGeneree, pk=pk, entree__author=request.user)
    if illu.statut != ImageGeneree.Statut.TERMINEE or not illu.image:
        return JsonResponse({'ok': False, 'error': 'Illustration pas prête.'}, status=400)
    ImageGeneree.objects.filter(entree=illu.entree, est_principale=True).update(est_principale=False)
    illu.est_principale = True
    illu.save(update_fields=['est_principale', 'updated_at'])
    return JsonResponse({'ok': True, 'illustration': _illu_payload(illu, request)})


@member_required
def illustration_download(request, pk):
    illu = get_object_or_404(ImageGeneree, pk=pk, entree__author=request.user)
    if not illu.image:
        raise Http404
    name = (getattr(illu.image, 'name', '') or '').lower()
    ext = 'webp' if name.endswith('.webp') else 'jpg' if name.endswith(('.jpg', '.jpeg')) else 'png'
    try:
        return FileResponse(
            illu.image.open('rb'),
            as_attachment=True,
            filename=f'illustration-{illu.pk}.{ext}',
        )
    except FileNotFoundError as exc:
        raise Http404 from exc


# --- Module 3 : Résumés (génération locale, sans LLM) ---


def _resume_analyse(resume: Resume):
    try:
        return resume.analyse
    except AnalyseEmotion.DoesNotExist:
        return None


@member_required
def resume_list(request):
    qs = Resume.objects.filter(author=request.user).select_related('analyse')
    type_filter = request.GET.get('type', '')
    if type_filter in dict(Resume.Type.choices):
        qs = qs.filter(type=type_filter)
    page_obj = Paginator(qs, 12).get_page(request.GET.get('page'))
    chart = resume_service.mood_chart_series(request.user, days=30)
    chart_max = max((p['score'] or 0) for p in chart) or 100

    # Axe 1 : Tendances et Corrélations calculées avec pandas
    trends = resume_service.calculate_mood_trends(request.user, days=30)
    correlations = resume_service.calculate_mood_correlations(request.user)

    # Axe 2 : Garde-fous de sécurité & Rappel d'introspection
    safety_alert = SafetyService.check_user_safety(request.user)
    SafetyService.check_inactivity_and_notify(request.user)

    available_entries = (
        EntreeJournal.objects.filter(author=request.user)
        .order_by('-entry_date', '-created_at')
    )

    return render(
        request,
        'front/resume_list.html',
        {
            'page_obj': page_obj,
            'type_filter': type_filter,
            'resume_types': Resume.Type.choices,
            'mood_chart': chart,
            'mood_chart_max': chart_max,
            'trends': trends,
            'correlations': correlations,
            'safety_alert': safety_alert,
            'available_entries': available_entries,
        },
    )


@member_required
def resume_detail(request, pk):
    resume = get_object_or_404(Resume.objects.select_related('analyse'), pk=pk, author=request.user)
    analyse = _resume_analyse(resume)
    mood_label = ''
    if analyse and analyse.emotion_principale:
        mood_label = dict(EntreeJournal.Mood.choices).get(
            analyse.emotion_principale, analyse.emotion_principale
        )
    breakdown = (analyse.details or {}).get('breakdown', []) if analyse else []
    return render(
        request,
        'front/resume_detail.html',
        {
            'resume': resume,
            'analyse': analyse,
            'mood_label': mood_label,
            'breakdown': breakdown,
            'mood_colors': MOOD_COLORS,
        },
    )


@member_required
def resume_edit(request, pk):
    resume = get_object_or_404(Resume, pk=pk, author=request.user)
    if request.method == 'POST':
        form = ResumeEditForm(request.POST, instance=resume)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.modifie_manuellement = True
            obj.save()
            messages.success(request, 'Résumé mis à jour.')
            return redirect(obj)
    else:
        form = ResumeEditForm(instance=resume)
    return render(request, 'front/resume_form.html', {'resume': resume, 'form': form})


@member_required
@require_POST
def resume_generate(request):
    resume_type = (request.POST.get('type') or Resume.Type.JOUR).strip()
    if resume_type not in dict(Resume.Type.choices):
        resume_type = Resume.Type.JOUR
    ref_raw = (request.POST.get('ref') or '').strip()
    ref = None
    if ref_raw:
        try:
            ref = date.fromisoformat(ref_raw)
        except ValueError:
            ref = None
    # Vérifier que l'utilisateur a bien des notes sur cette période
    start, end = resume_service.period_bounds(resume_type, ref)
    if not resume_service.entries_for_period(request.user, start, end).exists():
        if resume_type == Resume.Type.JOUR and ref:
            msg = f"Vous n'avez écrit aucune note le {ref.strftime('%d/%m/%Y')}."
        else:
            msg = "Aucune note trouvée sur cette période. Choisissez une date où vous avez écrit."
        messages.warning(request, msg)
        return redirect('journal:resume_list')

    try:
        ton = (request.POST.get('ton') or 'neutre').strip()
        resume = resume_service.generate_resume(request.user, resume_type, ref=ref, ton=ton, notify=True)
        messages.success(request, f'Résumé {resume.get_type_display().lower()} prêt.')
        return redirect(resume)
    except Exception as exc:
        messages.error(request, f'Génération impossible : {exc}')
        return redirect('journal:resume_list')


@member_required
@require_POST
def resume_regenerate(request, pk):
    resume = get_object_or_404(Resume, pk=pk, author=request.user)
    try:
        resume = resume_service.regenerate_resume(resume, notify=True)
        messages.success(request, 'Résumé régénéré (version locale).')
        return redirect(resume)
    except Exception as exc:
        messages.error(request, f'Régénération impossible : {exc}')
        return redirect(resume)


@member_required
@require_POST
def resume_delete(request, pk):
    resume = get_object_or_404(Resume, pk=pk, author=request.user)
    resume.delete()
    messages.success(request, 'Résumé supprimé.')
    return redirect('journal:resume_list')


# --- Module 5 : Photos & personnes ---


def _attach_album_covers(user, albums):
    albums = list(albums)
    covers, counts = {}, {}
    ids = [a.pk for a in albums]
    if ids:
        for photo in Photo.objects.filter(author=user, album_id__in=ids).select_related('entree'):
            counts[photo.album_id] = counts.get(photo.album_id, 0) + 1
            covers.setdefault(photo.album_id, photo)
    for album in albums:
        album.cover = covers.get(album.pk)
        album.n_photos = counts.get(album.pk, 0)
    return albums


def _attach_people_faces(user, personnes):
    personnes = list(personnes)
    face_photos = {}
    ids = [p.pk for p in personnes]
    if ids:
        for visage in VisageDetecte.objects.filter(
            personne_id__in=ids, photo__author=user
        ).select_related('photo', 'photo__entree'):
            if visage.personne_id not in face_photos and visage.photo_id:
                face_photos[visage.personne_id] = visage.photo
    for personne in personnes:
        personne.face_photo = face_photos.get(personne.pk)
    return personnes


def _group_photos_by_date(photos):
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    groups = []
    for key, items in groupby(photos, key=lambda p: p.date_prise or p.created_at.date()):
        groups.append(
            {
                'date': key,
                'is_today': key == today,
                'is_yesterday': key == yesterday,
                'photos': list(items),
            }
        )
    return groups


@member_required
def photo_hub(request):
    """Bibliothèque type Google Photos / iPhone : dates, personnes, albums."""
    synced = photo_service.sync_photos_from_entries(request.user)
    photos = Photo.objects.filter(author=request.user).select_related('entree', 'album')
    personnes = _attach_people_faces(request.user, Personne.objects.filter(author=request.user)[:16])
    albums = _attach_album_covers(request.user, Album.objects.filter(author=request.user))
    page_obj = Paginator(photos, 60).get_page(request.GET.get('page'))
    return render(
        request,
        'front/photo_hub.html',
        {
            'page_obj': page_obj,
            'date_groups': _group_photos_by_date(page_obj.object_list),
            'photo_count': photos.count(),
            'personne_count': Personne.objects.filter(author=request.user).count(),
            'album_count': len(albums),
            'personnes': personnes,
            'album_previews': [a for a in albums if a.n_photos][:10],
            'synced': synced,
            'upload_form': PhotoUploadForm(request.user),
            'face_consent': photo_service.user_has_face_consent(request.user),
            'photos_nav': 'photos',
        },
    )


@member_required
@require_POST
def photo_consent(request):
    enabled = request.POST.get('consentement') in ('1', 'on', 'true')
    request.user.consentement_reconnaissance_faciale = enabled
    request.user.save(update_fields=['consentement_reconnaissance_faciale'])
    if enabled:
        messages.success(request, 'Consentement enregistré. La détection de visages est activée.')
    else:
        messages.info(request, 'Reconnaissance faciale désactivée. Les encodages existants restent jusqu’à suppression.')
    return redirect(request.POST.get('next') or 'journal:photo_hub')


@member_required
@require_POST
def photo_upload(request):
    form = PhotoUploadForm(request.user, request.POST, request.FILES)
    if form.is_valid():
        photo = form.save(commit=False)
        photo.author = request.user
        photo.source = 'upload'
        upload = request.FILES.get('image')
        if upload:
            upload.seek(0)
            filename = (upload.name or 'photo.jpg').rsplit('/', 1)[-1]
            if not photo.titre:
                photo.titre = filename
            photo_service.apply_image_bytes(photo, upload.read(), filename)
        photo.save()
        if photo_service.user_has_face_consent(request.user):
            photo.statut_detection = Photo.StatutDetection.EN_COURS
            photo.save(update_fields=['statut_detection', 'updated_at'])
            photo_jobs.queue_face_detection(str(photo.pk), notify=True)
            messages.success(request, 'Photo ajoutée. Détection des visages en cours…')
        else:
            messages.success(request, 'Photo ajoutée. Activez le consentement pour lancer la détection.')
        return redirect(photo)
    messages.error(request, 'Upload impossible — vérifiez le format (JPG, PNG, WEBP, GIF) et la taille.')
    return redirect('journal:photo_hub')


@member_required
def photo_detail(request, pk):
    photo = get_object_or_404(
        Photo.objects.select_related('entree', 'album').prefetch_related('visages__personne'),
        pk=pk,
        author=request.user,
    )
    album_form = PhotoAlbumForm(request.user, instance=photo)
    visage_form = VisageManuelForm(request.user)
    personnes = Personne.objects.filter(author=request.user)
    visages = [
        v
        for v in photo.visages.select_related('personne')
        if v.statut != VisageDetecte.Statut.REJETE
    ]
    named = sum(1 for v in visages if v.personne_id)
    return render(
        request,
        'front/photo_detail.html',
        {
            'photo': photo,
            'album_form': album_form,
            'visage_form': visage_form,
            'personnes': personnes,
            'visages': visages,
            'visages_count': len(visages),
            'visages_named': named,
            'visages_unnamed': len(visages) - named,
            'face_consent': photo_service.user_has_face_consent(request.user),
            'detect_pending': photo.statut_detection == Photo.StatutDetection.EN_COURS,
        },
    )


@member_required
def photo_media(request, pk):
    photo = get_object_or_404(Photo.objects.select_related('entree'), pk=pk, author=request.user)
    if request.GET.get('thumb') and photo.miniature:
        field = photo.miniature
    else:
        field = photo.resolve_file()
    if not field:
        raise Http404
    try:
        handle = field.open('rb')
    except FileNotFoundError as exc:
        raise Http404 from exc
    content_type = mimetypes.guess_type(field.name)[0] or 'application/octet-stream'
    return FileResponse(handle, content_type=content_type)


@member_required
@require_POST
def photo_update_meta(request, pk):
    photo = get_object_or_404(Photo, pk=pk, author=request.user)
    form = PhotoAlbumForm(request.user, request.POST, instance=photo)
    if form.is_valid():
        photo = form.save()
        if photo.album_id:
            messages.success(request, f'Photo enregistrée dans l’album « {photo.album.titre} ».')
            return redirect(photo.album)
        messages.success(request, 'Photo mise à jour.')
    else:
        messages.error(request, 'Impossible d’enregistrer l’album.')
    return redirect(photo)


@member_required
@require_POST
def photo_detect(request, pk):
    photo = get_object_or_404(Photo, pk=pk, author=request.user)
    if not photo_service.user_has_face_consent(request.user):
        messages.error(request, 'Activez d’abord le consentement reconnaissance faciale (RGPD).')
        return redirect(photo)
    try:
        visages = photo_service.detect_faces(photo, notify=True)
        visibles = [v for v in visages if v.statut != VisageDetecte.Statut.REJETE]
        n = len(visibles)
        named = sum(1 for v in visibles if v.personne_id)
        if n == 0:
            messages.info(request, 'Aucun visage détecté. Cliquez la photo pour en ajouter un manuellement.')
        elif named:
            messages.success(
                request,
                f'{n} visage{"s" if n > 1 else ""} détecté{"s" if n > 1 else ""} — {named} déjà reconnu{"s" if named > 1 else ""}. Vérifiez les cadres.',
            )
        else:
            messages.success(
                request,
                f'{n} visage{"s" if n > 1 else ""} détecté{"s" if n > 1 else ""}. Nommez-les dans le panneau de droite.',
            )
    except photo_service.FaceConsentRequired as exc:
        messages.error(request, str(exc))
    except Exception as exc:
        messages.error(request, f'Détection impossible : {exc}')
    return redirect(photo)


@member_required
def photo_detect_status(request, pk):
    photo = get_object_or_404(Photo, pk=pk, author=request.user)
    return JsonResponse({
        'ok': True,
        'statut': photo.statut_detection,
        'erreur': photo.erreur_detection,
        'visages': photo.visages.count(),
        'done': photo.statut_detection in (
            Photo.StatutDetection.TERMINEE,
            Photo.StatutDetection.ERREUR,
        ),
    })


@member_required
@require_POST
def photo_add_face(request, pk):
    photo = get_object_or_404(Photo, pk=pk, author=request.user)
    form = VisageManuelForm(request.user, request.POST)
    if form.is_valid():
        photo_service.add_manual_face(
            photo,
            personne=form.cleaned_data.get('personne'),
            x=form.cleaned_data['x'],
            y=form.cleaned_data['y'],
            largeur=form.cleaned_data['largeur'],
            hauteur=form.cleaned_data['hauteur'],
        )
        messages.success(request, 'Visage ajouté manuellement.')
    else:
        messages.error(request, 'Formulaire visage invalide.')
    return redirect(photo)


@member_required
@require_POST
def visage_assign(request, pk):
    visage = get_object_or_404(VisageDetecte.objects.select_related('photo'), pk=pk, photo__author=request.user)
    personne_id = (request.POST.get('personne') or '').strip()
    if personne_id:
        personne = get_object_or_404(Personne, pk=personne_id, author=request.user)
        photo_service.assign_personne(visage, personne)
        messages.success(request, f'Visage validé : {personne.nom}.')
    else:
        photo_service.assign_personne(visage, None)
        messages.success(request, 'Personne retirée.')
    return redirect(visage.photo)


@member_required
@require_POST
def visage_nommer(request, pk):
    visage = get_object_or_404(VisageDetecte.objects.select_related('photo'), pk=pk, photo__author=request.user)
    nom = (request.POST.get('nom') or '').strip()
    relation = (request.POST.get('relation') or '').strip()
    try:
        photo_service.nommer_visage(visage, nom, author=request.user, relation=relation)
        messages.success(request, f'Visage nommé « {nom} ». Ses prochaines photos seront reconnues automatiquement.')
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect(visage.photo)


@member_required
@require_POST
def visage_valider(request, pk):
    visage = get_object_or_404(VisageDetecte.objects.select_related('photo'), pk=pk, photo__author=request.user)
    if not visage.personne_id:
        messages.error(request, 'Assignez une personne avant de valider.')
        return redirect(visage.photo)
    photo_service.assign_personne(visage, visage.personne, statut=VisageDetecte.Statut.VALIDE)
    messages.success(request, 'Suggestion validée.')
    return redirect(visage.photo)


@member_required
@require_POST
def visage_rejeter(request, pk):
    visage = get_object_or_404(VisageDetecte.objects.select_related('photo'), pk=pk, photo__author=request.user)
    photo_service.rejeter_visage(visage)
    messages.info(request, 'Suggestion rejetée.')
    return redirect(visage.photo)


@member_required
@require_POST
def visage_delete(request, pk):
    visage = get_object_or_404(VisageDetecte.objects.select_related('photo'), pk=pk, photo__author=request.user)
    photo = visage.photo
    visage.delete()
    messages.success(request, 'Visage retiré.')
    return redirect(photo)


@member_required
@require_POST
def photo_delete(request, pk):
    photo = get_object_or_404(Photo, pk=pk, author=request.user)
    if photo.image:
        photo.image.delete(save=False)
    photo.delete()
    messages.success(request, 'Photo retirée de l’index.')
    return redirect('journal:photo_hub')


@member_required
def personne_list(request):
    personnes = _attach_people_faces(request.user, Personne.objects.filter(author=request.user))
    return render(
        request,
        'front/personne_list.html',
        {'personnes': personnes, 'form': PersonneForm(), 'photos_nav': 'people'},
    )


@member_required
@require_POST
def personne_create(request):
    form = PersonneForm(request.POST, request.FILES)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.author = request.user
        obj.save()
        messages.success(request, f'Personne « {obj.nom} » créée.')
        return redirect(obj)
    messages.error(request, 'Nom invalide.')
    return redirect('journal:personne_list')


@member_required
def personne_detail(request, pk):
    personne = get_object_or_404(Personne, pk=pk, author=request.user)
    visages = personne.visages.select_related('photo').order_by('-created_at')
    photos = Photo.objects.filter(author=request.user, visages__personne=personne).distinct()
    if request.method == 'POST':
        form = PersonneForm(request.POST, request.FILES, instance=personne)
        if form.is_valid():
            form.save()
            messages.success(request, 'Personne mise à jour.')
            return redirect(personne)
    else:
        form = PersonneForm(instance=personne)
    fusion_form = PersonneFusionForm(request.user, personne.pk)
    return render(
        request,
        'front/personne_detail.html',
        {
            'personne': personne,
            'form': form,
            'fusion_form': fusion_form,
            'visages': visages,
            'photos': photos,
            'has_biometric': bool(personne.encoding_ref or visages.filter(encoding__isnull=False).exclude(encoding=[]).exists()),
            'photos_nav': 'people',
        },
    )


@member_required
@require_POST
def personne_merge(request, pk):
    """Fusionne la personne courante dans une autre (bonus)."""
    personne = get_object_or_404(Personne, pk=pk, author=request.user)
    form = PersonneFusionForm(request.user, personne.pk, request.POST)
    if form.is_valid():
        cible = form.cleaned_data['cible']
        photo_service.merge_personnes(personne, cible)
        messages.success(request, f'Fusionné dans « {cible.nom} ».')
        return redirect(cible)
    messages.error(request, 'Fusion impossible.')
    return redirect(personne)


@member_required
@require_POST
def personne_delete_biometrie(request, pk):
    """Supprime les données biométriques (RGPD)."""
    personne = get_object_or_404(Personne, pk=pk, author=request.user)
    photo_service.delete_biometric_data(personne)
    messages.success(request, 'Données biométriques supprimées.')
    return redirect(personne)


@member_required
def personne_media(request, pk):
    """Sert la photo (avatar) d'une personne."""
    personne = get_object_or_404(Personne, pk=pk, author=request.user)
    if not personne.photo:
        raise Http404
    try:
        handle = personne.photo.open('rb')
    except FileNotFoundError as exc:
        raise Http404 from exc
    content_type = mimetypes.guess_type(personne.photo.name)[0] or 'image/jpeg'
    return FileResponse(handle, content_type=content_type)


@member_required
@require_POST
def personne_delete(request, pk):
    personne = get_object_or_404(Personne, pk=pk, author=request.user)
    personne.delete()
    messages.success(request, 'Personne supprimée.')
    return redirect('journal:personne_list')


@member_required
def album_list(request):
    albums = _attach_album_covers(
        request.user, Album.objects.filter(author=request.user).select_related('personne')
    )
    people_albums = [a for a in albums if a.est_auto and a.personne_id and a.n_photos]
    my_albums = [a for a in albums if not a.est_auto and a.n_photos]
    empty_albums = [a for a in albums if a.n_photos == 0]
    personnes = _attach_people_faces(
        request.user,
        Personne.objects.filter(author=request.user),
    )
    return render(
        request,
        'front/album_list.html',
        {
            'albums': albums,
            'people_albums': people_albums,
            'my_albums': my_albums,
            'empty_albums': empty_albums,
            'personnes': personnes,
            'form': AlbumForm(),
            'photos_nav': 'albums',
        },
    )


@member_required
@require_POST
def album_create(request):
    form = AlbumForm(request.POST)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.author = request.user
        obj.save()
        messages.success(request, f'Album « {obj.titre} » créé.')
        return redirect(obj)
    messages.error(request, 'Titre invalide.')
    return redirect('journal:album_list')


@member_required
def album_detail(request, pk):
    album = get_object_or_404(Album.objects.select_related('personne'), pk=pk, author=request.user)
    photos = list(album.photos.select_related('entree').prefetch_related('visages__personne'))
    albums = Album.objects.filter(author=request.user)
    seen_p = {}
    personnes = []
    for photo in photos:
        for visage in photo.visages.all():
            if visage.personne_id and visage.personne_id not in seen_p:
                seen_p[visage.personne_id] = True
                personnes.append(visage.personne)
            if len(personnes) >= 12:
                break
        if len(personnes) >= 12:
            break
    if album.personne_id and album.personne_id not in seen_p:
        personnes.insert(0, album.personne)
    if request.method == 'POST':
        form = AlbumForm(request.POST, instance=album)
        if form.is_valid():
            form.save()
            messages.success(request, 'Album mis à jour.')
            return redirect(album)
    else:
        form = AlbumForm(instance=album)
    return render(
        request,
        'front/album_detail.html',
        {
            'album': album,
            'form': form,
            'photos': photos,
            'date_groups': _group_photos_by_date(photos),
            'albums': albums,
            'personnes': personnes,
            'photos_nav': 'albums',
        },
    )


@member_required
@require_POST
def album_delete(request, pk):
    album = get_object_or_404(Album, pk=pk, author=request.user)
    album.delete()
    messages.success(request, 'Album supprimé.')
    return redirect('journal:album_list')


@member_required
@require_POST
def ai_suggest_title(request):
    """Axe 3 : Suggère un titre court via IA ou extraction locale."""
    body = _json_body(request)
    content = body.get('content') or request.POST.get('content') or ''
    title = journal_ai.suggerer_titre(content=content)
    return JsonResponse({'ok': True, 'title': title})


@member_required
@require_POST
def ai_extract_intentions(request):
    """Axe 3 : Extrait les intentions / objectifs détectés dans une entrée."""
    body = _json_body(request)
    content = body.get('content') or request.POST.get('content') or ''
    intentions = journal_ai.extraire_intentions(content=content)
    return JsonResponse({'ok': True, 'intentions': intentions})


@member_required
@require_POST
def reminder_create_from_intention(request):
    """Axe 3 : Crée automatiquement un rappel concret à partir d'une intention."""
    body = _json_body(request)
    title = (body.get('title') or request.POST.get('title') or '').strip()
    note = (body.get('note') or request.POST.get('note') or '').strip()
    if not title:
        return JsonResponse({'ok': False, 'error': 'Titre requis.'}, status=400)
    
    # Échéance par défaut : demain matin 09:00
    demain = timezone.localdate() + timedelta(days=1)
    remind_at = timezone.make_aware(timezone.datetime.combine(demain, timezone.datetime.min.time().replace(hour=9)))
    reminder = Reminder.objects.create(
        owner=request.user,
        title=title,
        note=note,
        remind_at=remind_at,
    )
    return JsonResponse({'ok': True, 'reminder_id': str(reminder.pk), 'title': reminder.title})


@member_required
def resume_pdf(request, pk):
    """Axe 6 — Téléchargement du résumé au format PDF Livre Souvenir."""
    resume = get_object_or_404(Resume, pk=pk, author=request.user)
    pdf_buffer = pdf_service.generate_livre_souvenir_pdf(resume)
    clean_label = resume.periode_label.replace('/', '-').replace(' ', '_')
    filename = f"Livre_Souvenir_{clean_label}.pdf"
    return FileResponse(pdf_buffer, as_attachment=True, filename=filename, content_type='application/pdf')


@member_required
@require_POST
def resume_translate(request, pk):
    """Axe 6 — Traduction multilingue du résumé en Arabe ou Anglais."""
    resume = get_object_or_404(Resume, pk=pk, author=request.user)
    body = _json_body(request)
    langue = (body.get('langue') or request.POST.get('langue') or 'ar').strip().lower()
    if langue not in ['ar', 'en', 'fr']:
        langue = 'ar'

    if langue == 'fr':
        return JsonResponse({'ok': True, 'traduction': resume.contenu, 'langue': 'fr'})

    trads = resume.traductions or {}
    if langue in trads and trads[langue]:
        return JsonResponse({'ok': True, 'traduction': trads[langue], 'langue': langue})

    traduction = journal_ai.traduire_texte(resume.contenu, target_lang=langue)
    trads[langue] = traduction
    resume.traductions = trads
    resume.save(update_fields=['traductions'])
    return JsonResponse({'ok': True, 'traduction': traduction, 'langue': langue})

# --- Module Amin: voix/beat, meteo, assistant ---
def _musique_payload(m: MusiqueGeneree, entry=None):
    url = ''
    if m.audio and m.statut == MusiqueGeneree.Statut.TERMINEE:
        url = reverse('journal:musique_media', args=[m.pk])
    meta = music_ai.parse_meta(m.prompt or '')
    voice_url = ''
    ent = entry or getattr(m, 'entree', None)
    if ent is not None and getattr(ent, 'audio', None):
        voice_url = reverse('journal:entry_media', args=[ent.pk, 'audio'])
    return {
        'id': str(m.pk),
        'style': m.style,
        'style_label': m.get_style_display(),
        'statut': m.statut,
        'statut_label': m.get_statut_display(),
        'erreur': m.erreur,
        'source': m.source,
        'prompt': (m.prompt or '').split('<!--bpm:')[0].strip(),
        'duree_secondes': m.duree_secondes,
        'url': url,
        'bpm': meta.get('bpm') or music_ai.style_bpm(m.style),
        'mixed': bool(meta.get('mixed')),
        'voice_url': voice_url,
    }


@member_required
@require_POST
def musique_generate(request, pk):
    """Génère un beat calé sur la voix, puis mixe voix+beat si possible."""
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if music_ai.quota_remaining(request.user) <= 0:
        return JsonResponse(
            {
                'ok': False,
                'error': f'Quota mensuel musique atteint ({music_ai.monthly_quota_limit()}).',
            },
            status=429,
        )
    body = _json_body(request)
    style = body.get('style') or MusiqueGeneree.Style.LOFI
    if style not in dict(MusiqueGeneree.Style.choices):
        style = MusiqueGeneree.Style.LOFI
    prefer_hf = bool(body.get('prefer_hf', True))

    text_src = ''
    voice_duration = 0.0
    voice_path = None
    try:
        nv = entry.note_vocale
        text_src = (nv.transcription_corrigee or nv.transcription_brute or '').strip()
        voice_duration = float(nv.duree_secondes or 0)
    except NoteVocale.DoesNotExist:
        pass
    if not text_src:
        text_src = (entry.content or '').strip()
    if entry.audio:
        try:
            voice_path = entry.audio.path
        except Exception:
            voice_path = None

    prompt = music_ai.build_prompt(
        style=style, title=entry.title, content=text_src, mood=entry.mood
    )
    musique = MusiqueGeneree.objects.create(
        entree=entry,
        style=style,
        prompt=prompt,
        statut=MusiqueGeneree.Statut.EN_COURS,
    )
    try:
        music_ai.generate_and_save(
            musique,
            title=entry.title,
            content=text_src,
            mood=entry.mood,
            prefer_hf=prefer_hf,
            voice_path=voice_path,
            voice_duration=voice_duration,
        )
    except Exception as exc:
        musique.statut = MusiqueGeneree.Statut.ERREUR
        musique.erreur = str(exc)[:400]
        musique.save(update_fields=['statut', 'erreur', 'updated_at'])
        return JsonResponse(
            {'ok': False, 'error': musique.erreur, 'musique': _musique_payload(musique, entry)},
            status=503,
        )

    return JsonResponse(
        {
            'ok': True,
            'musique': _musique_payload(musique, entry),
            'quota_left': music_ai.quota_remaining(request.user),
        }
    )


@member_required
def musique_media(request, pk):
    musique = get_object_or_404(MusiqueGeneree, pk=pk, entree__author=request.user)
    if not musique.audio:
        raise Http404
    from .safe_storage import sniff_content_type

    handle = musique.audio.open('rb')
    header = handle.read(32)
    handle.seek(0)
    ctype = sniff_content_type(musique.audio.name, header)
    if ctype == 'application/octet-stream':
        # WAV local sauvegardé en .bin
        if header[:4] == b'RIFF':
            ctype = 'audio/wav'
        else:
            ctype = 'audio/mpeg'
    return FileResponse(handle, content_type=ctype)


@member_required
@require_POST

def weather_api(request):
    """Météo + coords pour la popup carte (Open-Meteo, sans clé)."""
    from . import weather_service
    from .weather_service import fetch_weather, resolve_place

    q = (request.GET.get('q') or '').strip()
    lat_raw = request.GET.get('lat')
    lon_raw = request.GET.get('lon')
    lat = lon = None
    try:
        if lat_raw not in (None, '') and lon_raw not in (None, ''):
            lat = float(lat_raw)
            lon = float(lon_raw)
    except (TypeError, ValueError):
        lat = lon = None

    place = resolve_place(query=q or None, lat=lat, lon=lon)
    weather = fetch_weather(place['lat'], place['lon'])
    if not weather:
        detail = weather_service.last_error() or 'Météo indisponible pour le moment.'
        return JsonResponse({'ok': False, 'error': detail}, status=502)
    request.session['weather_place'] = {
        'name': place.get('name'),
        'lat': place['lat'],
        'lon': place['lon'],
    }
    return JsonResponse({'ok': True, 'place': place, 'weather': weather})


@member_required
@require_POST
def assistant_chat(request):
    """Assistant applicatif (OpenRouter gratuit / Groq fallback)."""
    from .assistant_service import ask_assistant

    body = _json_body(request)
    message = (body.get('message') or '').strip()
    history = body.get('history') if isinstance(body.get('history'), list) else []
    if not message:
        return JsonResponse({'ok': False, 'error': 'Écrivez une question.'}, status=400)
    try:
        answer, provider = ask_assistant(message, history)
    except RuntimeError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=503)
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': f'Assistant indisponible : {exc}'}, status=502)
    return JsonResponse({'ok': True, 'answer': answer, 'provider': provider})
