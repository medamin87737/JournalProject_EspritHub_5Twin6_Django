from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Administrateur'
        USER = 'user', 'Utilisateur'

    email = models.EmailField('adresse e-mail', unique=True)
    role = models.CharField('rôle', max_length=10, choices=Role.choices, default=Role.USER)

    class Meta:
        verbose_name = 'utilisateur'
        verbose_name_plural = 'utilisateurs'
        ordering = ['-date_joined']

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    def save(self, *args, **kwargs):
        # The role drives back-office access; a superuser is always an administrator.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.role == self.Role.ADMIN
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            kwargs['update_fields'] = {*update_fields, 'role', 'is_staff'}
        super().save(*args, **kwargs)
