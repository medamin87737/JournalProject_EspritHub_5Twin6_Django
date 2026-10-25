from django.urls import path

from . import views

app_name = 'journal'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('journal/', views.entry_list, name='entry_list'),
    path('journal/nouvelle/', views.entry_create, name='entry_create'),
    path('journal/exporter/', views.export_entries, name='export'),
    path('journal/calendrier/', views.calendar_view, name='calendar'),
    path('journal/il-y-a-un-an/', views.year_ago, name='year_ago'),
    path('journal/<oid:pk>/', views.entry_detail, name='entry_detail'),
    path('journal/<oid:pk>/modifier/', views.entry_update, name='entry_update'),
    path('journal/<oid:pk>/supprimer/', views.entry_delete, name='entry_delete'),
    path('journal/<oid:pk>/media/<str:kind>/', views.entry_media, name='entry_media'),
    path('souvenirs/', views.memories, name='memories'),
    path('bilan/', views.insights, name='insights'),
    path('rappels/', views.reminder_list, name='reminders'),
    path('rappels/<oid:pk>/modifier/', views.reminder_update, name='reminder_update'),
    path('rappels/<oid:pk>/basculer/', views.reminder_toggle, name='reminder_toggle'),
    path('rappels/<oid:pk>/supprimer/', views.reminder_delete, name='reminder_delete'),
    path('notifications/', views.notification_center, name='notifications'),
    path('notifications/<oid:pk>/lue/', views.notification_mark_read, name='notification_read'),
    path('notifications/tout-lu/', views.notification_mark_all_read, name='notifications_read_all'),
    path('ia/aide-ecriture/', views.ai_aide_ecriture, name='ai_aide'),
    path('ia/auto-tags/', views.ai_auto_tags, name='ai_tags'),
    path('ia/humeur/', views.ai_detect_mood, name='ai_mood'),
    path('ia/prompt-du-jour/', views.ai_refresh_prompt, name='ai_prompt'),
    path('ia/transcrire-audio/', views.ai_transcribe_audio, name='ai_transcribe'),
    path('journal/<oid:pk>/note-vocale/', views.note_vocale_status, name='note_vocale_status'),
    path('journal/<oid:pk>/note-vocale/retranscrire/', views.note_vocale_retranscribe, name='note_vocale_retranscribe'),
    path('journal/<oid:pk>/note-vocale/texte/', views.note_vocale_save_text, name='note_vocale_save_text'),
    path('illustrations/', views.illustrations_gallery, name='illustrations'),
    path('illustrations/<oid:pk>/media/', views.illustration_media, name='illustration_media'),
    path('illustrations/<oid:pk>/telecharger/', views.illustration_download, name='illustration_download'),
    path('illustrations/<oid:pk>/principale/', views.illustration_set_main, name='illustration_set_main'),
    path('illustrations/<oid:pk>/statut/', views.illustration_status, name='illustration_status'),
    path('journal/<oid:pk>/illustration/style/', views.illustration_suggest_style, name='illustration_suggest_style'),
    path('journal/<oid:pk>/illustration/prompt/', views.illustration_build_prompt, name='illustration_build_prompt'),
    path('journal/<oid:pk>/illustration/generer/', views.illustration_generate, name='illustration_generate'),
]
