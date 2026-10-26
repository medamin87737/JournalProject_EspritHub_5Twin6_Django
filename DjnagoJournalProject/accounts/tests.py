from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

import pyotp

from . import security as sec

User = get_user_model()


class ProfileSecurityTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            'maya', 'maya@example.com', 'S3cure-pass!', first_name='Maya',
        )

    def test_profile_requires_login(self):
        self.assertEqual(self.client.get(reverse('profile')).status_code, 302)

    def test_profile_renders(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Double authentification')
        self.assertContains(response, 'Zone dangereuse')

    def test_email_change_resets_verification(self):
        self.user.email_verified = True
        self.user.save(update_fields=['email_verified'])
        self.client.force_login(self.user)
        self.client.post(reverse('profile'), {
            'first_name': 'Maya', 'last_name': '', 'email': 'maya2@example.com',
        })
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'maya2@example.com')
        self.assertFalse(self.user.email_verified)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_email_verify_flow(self):
        self.client.force_login(self.user)
        self.assertFalse(self.user.email_verified)
        self.client.post(reverse('email_verify_send'))
        self.assertEqual(len(mail.outbox), 1)
        token = sec.make_email_token(self.user)
        response = self.client.get(reverse('email_verify_confirm', kwargs={'token': token}))
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)

    def test_totp_setup_and_login_gate(self):
        self.client.force_login(self.user)
        setup = self.client.get(reverse('totp_setup'))
        self.assertEqual(setup.status_code, 200)
        secret = self.client.session['pending_totp_secret']
        code = pyotp.TOTP(secret).now()
        self.client.post(reverse('totp_setup'), {'code': code})
        self.user.refresh_from_db()
        self.assertTrue(self.user.totp_enabled)

        self.client.logout()
        response = self.client.post(reverse('login'), {
            'username': 'maya', 'password': 'S3cure-pass!',
        })
        self.assertRedirects(response, reverse('login_2fa'))
        bad = self.client.post(reverse('login_2fa'), {'code': '000000'})
        self.assertEqual(bad.status_code, 200)
        good = self.client.post(reverse('login_2fa'), {'code': pyotp.TOTP(self.user.totp_secret).now()})
        self.assertEqual(good.status_code, 302)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

    def test_deactivate_account(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('account_deactivate'), {'password': 'S3cure-pass!'})
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_delete_account(self):
        self.client.force_login(self.user)
        pk = self.user.pk
        response = self.client.post(reverse('account_delete'), {'password': 'S3cure-pass!'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(pk=pk).exists())
