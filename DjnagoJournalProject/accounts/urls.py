from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('connexion/', views.LoginView.as_view(), name='login'),
    path('connexion/2fa/', views.login_2fa, name='login_2fa'),
    path('deconnexion/', auth_views.LogoutView.as_view(), name='logout'),
    path('inscription/', views.signup, name='signup'),
    path('profil/', views.profile, name='profile'),
    path('profil/photo/', views.profile_photo, name='profile_photo'),
    path('profil/photo/supprimer/', views.profile_photo_delete, name='profile_photo_delete'),
    path('profil/photo/media/', views.profile_photo_media, name='profile_photo_media'),
    path('profil/email/envoyer/', views.email_verify_send, name='email_verify_send'),
    path('profil/email/confirmer/<str:token>/', views.email_verify_confirm, name='email_verify_confirm'),
    path('profil/2fa/activer/', views.totp_setup, name='totp_setup'),
    path('profil/2fa/desactiver/', views.totp_disable, name='totp_disable'),
    path('profil/desactiver/', views.account_deactivate, name='account_deactivate'),
    path('profil/supprimer/', views.account_delete, name='account_delete'),
    path('mot-de-passe/modifier/', views.PasswordChangeView.as_view(), name='password_change'),
    path('mot-de-passe/oublie/', views.PasswordResetView.as_view(), name='password_reset'),
    path('mot-de-passe/oublie/envoye/', views.PasswordResetDoneView.as_view(), name='password_reset_done'),
    path(
        'mot-de-passe/reinitialiser/<uidb64>/<token>/',
        views.PasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path(
        'mot-de-passe/reinitialiser/termine/',
        views.PasswordResetCompleteView.as_view(),
        name='password_reset_complete',
    ),
]
