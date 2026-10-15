from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'role', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active', 'is_superuser')
    fieldsets = UserAdmin.fieldsets + (('Rôle', {'fields': ('role',)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('Rôle', {'fields': ('email', 'role')}),)
