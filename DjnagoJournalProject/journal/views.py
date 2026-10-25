import calendar
import csv
import mimetypes
from collections import Counter
from datetime import date, datetime, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import member_required
from .forms import EntryForm, RappelQuotidienForm, ReminderForm, UnlockEntryForm
from .models import EntreeJournal, Notification, Rappel, Reminder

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
    }
    return render(request, 'front/dashboard.html', context)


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
    return render(request, 'front/entry_detail.html', {'entry': entry, 'newer': newer, 'older': older})


@member_required
def entry_create(request):
    initial = {}
    if request.GET.get('humeur') in MOOD_ORDER:
        initial['mood'] = request.GET['humeur']
    if request.GET.get('categorie') in EntreeJournal.Categorie.values:
        initial['categorie'] = request.GET['categorie']
    form = EntryForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        entry = form.save(commit=False)
        entry.author = request.user
        entry.save()
        form._apply_tags(entry)
        messages.success(request, 'Votre entrée a été enregistrée dans votre journal privé.')
        return redirect(entry)
    return render(request, 'front/entry_form.html', {'form': form, 'is_edit': False})


@member_required
def entry_update(request, pk):
    entry = get_object_or_404(EntreeJournal, pk=pk, author=request.user)
    if entry.est_verrouillee and not _can_read_locked(request, entry):
        messages.warning(request, 'Déverrouillez d’abord cette entrée pour la modifier.')
        return redirect(entry)
    form = EntryForm(request.POST or None, request.FILES or None, instance=entry)
    if request.method == 'POST' and form.is_valid():
        entry = form.save()
        messages.success(request, 'Les modifications ont été enregistrées.')
        return redirect(entry)
    return render(request, 'front/entry_form.html', {'form': form, 'is_edit': True, 'entry': entry})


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
    content_type = mimetypes.guess_type(field.name)[0] or 'application/octet-stream'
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
