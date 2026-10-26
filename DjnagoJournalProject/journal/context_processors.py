from django.conf import settings
from django.utils import timezone

# Médias 100 % locaux — plus d’Unsplash / Mixkit (lents / externes)
_STATIC = settings.STATIC_URL.rstrip('/') + '/img'

STOCK_MEDIA = {
    'hero_video': '',
    'hero_video_small': '',
    'living_video': '',
    'family': f'{_STATIC}/brand/logoApp.png',
    'picnic': f'{_STATIC}/brand/logoApp.png',
    'friends': f'{_STATIC}/brand/logoApp.png',
    'little_joys': f'{_STATIC}/brand/logoApp.png',
    'journal_desk': f'{_STATIC}/brand/logoApp.png',
    'writing': f'{_STATIC}/brand/logoApp.png',
    'planner': f'{_STATIC}/brand/logoApp.png',
}


def site(request):
    context = {'STOCK': STOCK_MEDIA, 'today': timezone.localdate(), 'DEBUG_MODE': settings.DEBUG}
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated and not getattr(user, 'is_admin', False):
        from .models import Notification

        # Un seul COUNT léger pour la pastille nav (évite 3 requêtes par page)
        context['nav_counts'] = {
            'notifications': Notification.objects.filter(recipient=user, lue=False).count(),
        }
    return context
