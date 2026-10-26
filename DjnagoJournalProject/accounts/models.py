from django.contrib.auth.models import AbstractUser
from django.db import models


def user_photo_upload_to(instance, filename):
    ext = (filename.rsplit('.', 1)[-1] if '.' in filename else 'pic').lower()
    return f'avatars/{instance.pk}.{ext}'


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Administrateur'
        USER = 'user', 'Utilisateur'

    email = models.EmailField('adresse e-mail', unique=True)
    role = models.CharField('rôle', max_length=10, choices=Role.choices, default=Role.USER)

    photo = models.ImageField(
        'photo de profil',
        upload_to=user_photo_upload_to,
        blank=True,
        null=True,
    )
    email_verified = models.BooleanField('e-mail vérifié', default=False)
    totp_secret = models.CharField('secret 2FA', max_length=64, blank=True, default='')
    totp_enabled = models.BooleanField('2FA activée', default=False)
    consentement_reconnaissance_faciale = models.BooleanField(
        'consentement reconnaissance faciale',
        default=False,
        help_text='Requis pour détecter et encoder les visages (RGPD).',
    )

    class Meta:
        verbose_name = 'utilisateur'
        verbose_name_plural = 'utilisateurs'
        ordering = ['-date_joined']

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def has_photo(self):
        return bool(self.photo)

    def save(self, *args, **kwargs):
        # The role drives back-office access; a superuser is always an administrator.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        self.is_staff = self.role == self.Role.ADMIN
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            kwargs['update_fields'] = {*update_fields, 'role', 'is_staff'}
        super().save(*args, **kwargs)
