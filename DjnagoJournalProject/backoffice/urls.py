from django.urls import path

from . import views

app_name = 'backoffice'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('utilisateurs/', views.user_list, name='user_list'),
    path('utilisateurs/nouveau/', views.user_create, name='user_create'),
    path('utilisateurs/<oid:pk>/', views.user_detail, name='user_detail'),
    path('utilisateurs/<oid:pk>/modifier/', views.user_update, name='user_update'),
    path('utilisateurs/<oid:pk>/mot-de-passe/', views.user_set_password, name='user_set_password'),
    path('utilisateurs/<oid:pk>/statut/', views.user_toggle_active, name='user_toggle_active'),
    path('utilisateurs/<oid:pk>/role/', views.user_set_role, name='user_set_role'),
    path('utilisateurs/<oid:pk>/supprimer/', views.user_delete, name='user_delete'),
]
