from collections import Counter
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from journal.models import Entry, Reminder

from .decorators import admin_required
from .forms import AdminSetPasswordForm, AdminUserCreateForm, AdminUserForm

User = get_user_model()


def _daily_series(queryset, field, days):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    since = timezone.now() - timedelta(days=days + 1)
    counts = Counter(
        timezone.localdate(moment) for moment in queryset.filter(**{f'{field}__gte': since}).values_list(field, flat=True)
    )
    series = [{'day': start + timedelta(days=i), 'count': counts.get(start + timedelta(days=i), 0)} for i in range(days)]
    peak = max((point['count'] for point in series), default=0) or 1
    for point in series:
        point['height'] = round(point['count'] * 100 / peak)
    return {'points': series, 'total': sum(point['count'] for point in series)}


def _ensure_can_manage(actor, target):
    if target.is_superuser and not actor.is_superuser:
        raise PermissionDenied


@admin_required
def dashboard(request):
    now = timezone.now()
    users = User.objects.all()
    context = {
        'kpis': {
            'users': users.count(),
            'active': users.filter(is_active=True).count(),
            'admins': users.filter(role=User.Role.ADMIN).count(),
            'new_30': users.filter(date_joined__gte=now - timedelta(days=30)).count(),
            'entries': Entry.objects.count(),
            'entries_7': Entry.objects.filter(created_at__gte=now - timedelta(days=7)).count(),
            'voice_notes': Entry.objects.exclude(audio='').count(),
            'reminders': Reminder.objects.filter(done=False).count(),
            'inactive_90': users.filter(is_active=True)
            .filter(Q(last_login__lt=now - timedelta(days=90)) | Q(last_login__isnull=True))
            .count(),
        },
        'signups': _daily_series(users, 'date_joined', 14),
        'activity': _daily_series(Entry.objects.all(), 'created_at', 14),
        'recent_users': users.order_by('-date_joined')[:6],
    }
    return render(request, 'backoffice/dashboard.html', context)


@admin_required
def user_list(request):
    users = User.objects.all()
    q = request.GET.get('q', '').strip()
    status = request.GET.get('statut', '')
    role = request.GET.get('role', '')
    order = request.GET.get('tri', 'recent')
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        )
    if status == 'actifs':
        users = users.filter(is_active=True)
    elif status == 'inactifs':
        users = users.filter(is_active=False)
    if role in User.Role.values:
        users = users.filter(role=role)
    orderings = {
        'recent': '-date_joined',
        'ancien': 'date_joined',
        'nom': 'username',
        'connexion': '-last_login',
    }
    users = users.order_by(orderings.get(order, '-date_joined'), 'pk')
    page_obj = Paginator(users, 15).get_page(request.GET.get('page'))
    entry_counts = Counter(
        Entry.objects.filter(author__in=[user.pk for user in page_obj]).values_list('author_id', flat=True)
    )
    for user in page_obj:
        user.entry_total = entry_counts.get(user.pk, 0)
    context = {
        'page_obj': page_obj,
        'filters': {'q': q, 'statut': status, 'role': role, 'tri': order},
        'has_filters': any([q, status, role]),
        'total': User.objects.count(),
        'roles': User.Role.choices,
    }
    return render(request, 'backoffice/user_list.html', context)


@admin_required
def user_detail(request, pk):
    target = get_object_or_404(User, pk=pk)
    entries = Entry.objects.filter(author=target)
    last_entry = entries.order_by('-created_at').values_list('created_at', flat=True).first()
    context = {
        'target': target,
        'activity': {
            'entries': entries.count(),
            'last_entry': last_entry,
            'voice_notes': entries.exclude(audio='').count(),
            'photos': entries.exclude(photo='').count(),
            'reminders': Reminder.objects.filter(owner=target, done=False).count(),
        },
        'can_manage': request.user.is_superuser or not target.is_superuser,
    }
    return render(request, 'backoffice/user_detail.html', context)


@admin_required
def user_create(request):
    form = AdminUserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        target = form.save()
        messages.success(request, f'Le compte « {target.username} » a été créé.')
        return redirect('backoffice:user_detail', pk=target.pk)
    return render(request, 'backoffice/user_form.html', {'form': form, 'is_edit': False})


@admin_required
def user_update(request, pk):
    target = get_object_or_404(User, pk=pk)
    _ensure_can_manage(request.user, target)
    form = AdminUserForm(request.POST or None, instance=target, actor=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Les informations du compte ont été mises à jour.')
        return redirect('backoffice:user_detail', pk=target.pk)
    return render(request, 'backoffice/user_form.html', {'form': form, 'is_edit': True, 'target': target})


@admin_required
def user_set_password(request, pk):
    target = get_object_or_404(User, pk=pk)
    _ensure_can_manage(request.user, target)
    form = AdminSetPasswordForm(target, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        if target == request.user:
            update_session_auth_hash(request, target)
        messages.success(request, f'Le mot de passe de « {target.username} » a été redéfini.')
        return redirect('backoffice:user_detail', pk=target.pk)
    return render(request, 'backoffice/user_password.html', {'form': form, 'target': target})


@admin_required
@require_POST
def user_toggle_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    _ensure_can_manage(request.user, target)
    if target == request.user:
        messages.error(request, 'Vous ne pouvez pas désactiver votre propre compte.')
    else:
        target.is_active = not target.is_active
        target.save(update_fields=['is_active'])
        state = 'réactivé' if target.is_active else 'désactivé'
        messages.success(request, f'Le compte « {target.username} » a été {state}.')
    return redirect('backoffice:user_detail', pk=target.pk)


@admin_required
@require_POST
def user_set_role(request, pk):
    target = get_object_or_404(User, pk=pk)
    _ensure_can_manage(request.user, target)
    role = request.POST.get('role')
    if role not in User.Role.values:
        messages.error(request, 'Rôle inconnu.')
    elif target == request.user and role != User.Role.ADMIN:
        messages.error(request, 'Vous ne pouvez pas retirer votre propre rôle d’administrateur.')
    elif target.is_superuser and role != User.Role.ADMIN:
        messages.error(request, 'Un super-administrateur reste toujours administrateur.')
    else:
        target.role = role
        target.save(update_fields=['role'])
        messages.success(request, f'« {target.username} » est maintenant {target.get_role_display().lower()}.')
    return redirect('backoffice:user_detail', pk=target.pk)


@admin_required
def user_delete(request, pk):
    target = get_object_or_404(User, pk=pk)
    _ensure_can_manage(request.user, target)
    if target == request.user:
        messages.error(request, 'Vous ne pouvez pas supprimer votre propre compte.')
        return redirect('backoffice:user_detail', pk=target.pk)
    if request.method == 'POST':
        username = target.username
        for entry in Entry.objects.filter(author=target):
            entry.delete()
        target.delete()
        messages.success(request, f'Le compte « {username} » et ses données ont été supprimés.')
        return redirect('backoffice:user_list')
    entry_total = Entry.objects.filter(author=target).count()
    return render(request, 'backoffice/user_confirm_delete.html', {'target': target, 'entry_total': entry_total})
