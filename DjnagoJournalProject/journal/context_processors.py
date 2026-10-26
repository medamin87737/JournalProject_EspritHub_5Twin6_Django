from django.conf import settings
from django.utils import timezone

# Médias gratuits (Unsplash photos + Mixkit vidéos) pour l’accueil public.
UNSPLASH = 'https://images.unsplash.com/'
STOCK_MEDIA = {
    # Mixkit CDN (gratuit) — écriture / quotidien
    'hero_video': 'https://assets.mixkit.co/videos/42655/42655-720.mp4',
    'hero_video_small': 'https://assets.mixkit.co/videos/42655/42655-360.mp4',
    'living_video': 'https://assets.mixkit.co/videos/49914/49914-720.mp4',
    # Unsplash (gratuit) — photos d’ambiance
    'writing': f'{UNSPLASH}photo-1455390582262-044cdead277a?auto=format&fit=crop&w=1600&q=80',
    'journal_desk': f'{UNSPLASH}photo-1517842645767-c639042777db?auto=format&fit=crop&w=1200&q=80',
    'family': f'{UNSPLASH}photo-1511895426328-dc8714191300?auto=format&fit=crop&w=1200&q=80',
    'picnic': f'{UNSPLASH}photo-1506784983877-45594efa4cbe?auto=format&fit=crop&w=1200&q=80',
    'friends': f'{UNSPLASH}photo-1529156069898-49953e39b3ac?auto=format&fit=crop&w=1200&q=80',
    'little_joys': f'{UNSPLASH}photo-1499750310107-5fef28a66643?auto=format&fit=crop&w=1200&q=80',
    'planner': f'{UNSPLASH}photo-1484480974693-6ca0a78fb36b?auto=format&fit=crop&w=1200&q=80',
}


def site(request):
    context = {'STOCK': STOCK_MEDIA, 'today': timezone.localdate(), 'DEBUG_MODE': settings.DEBUG}
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated and not getattr(user, 'is_admin', False):
        from .models import Notification

        context['nav_counts'] = {
            'notifications': Notification.objects.filter(recipient=user, lue=False).count(),
        }
    return context
