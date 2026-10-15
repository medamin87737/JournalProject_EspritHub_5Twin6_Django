from django.conf import settings
from django.utils import timezone

UNSPLASH = 'https://images.unsplash.com/'
MIXKIT = 'https://assets.mixkit.co/videos/'

STOCK_MEDIA = {
    'hero_video': f'{MIXKIT}42655/42655-720.mp4',
    'hero_video_small': f'{MIXKIT}42655/42655-360.mp4',
    'living_video': f'{MIXKIT}49914/49914-720.mp4',
    'family': f'{UNSPLASH}photo-1681311311317-a0561a8eef74?fit=crop&w=1600&q=78',
    'picnic': f'{UNSPLASH}photo-1558661092-f9ad8c1c63c1?fit=crop&w=1000&q=78',
    'friends': f'{UNSPLASH}photo-1635179850613-37de539a0a4d?fit=crop&w=1000&q=78',
    'little_joys': f'{UNSPLASH}photo-1627605235784-baa5fb9a92c7?fit=crop&w=1000&q=78',
    'journal_desk': f'{UNSPLASH}photo-1517842645767-c639042777db?fit=crop&w=1400&q=78',
    'writing': f'{UNSPLASH}photo-1455390582262-044cdead277a?fit=crop&w=1400&q=78',
    'planner': f'{UNSPLASH}photo-1506784983877-45594efa4cbe?fit=crop&w=1400&q=78',
}


def site(request):
    context = {'STOCK': STOCK_MEDIA, 'today': timezone.localdate(), 'DEBUG_MODE': settings.DEBUG}
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        from .models import Entry, Reminder

        context['nav_counts'] = {
            'entries': Entry.objects.filter(author=user).count(),
            'reminders': Reminder.objects.filter(owner=user, done=False).count(),
        }
    return context
