from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from journal.models import Entry

User = get_user_model()


class RoleModelTests(TestCase):
    def test_new_accounts_are_users(self):
        user = User.objects.create_user('lina', 'lina@example.com', 'S3cure-pass!')
        self.assertEqual(user.role, User.Role.USER)
        self.assertFalse(user.is_admin)
        self.assertFalse(user.is_staff)

    def test_role_drives_staff_flag(self):
        user = User.objects.create_user('lina', 'lina@example.com', 'S3cure-pass!', role=User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        user.role = User.Role.USER
        user.save(update_fields=['role'])
        user.refresh_from_db()
        self.assertFalse(user.is_staff)

    def test_superuser_is_always_admin(self):
        boss = User.objects.create_superuser('boss', 'boss@example.com', 'B0ss-pass!')
        self.assertEqual(boss.role, User.Role.ADMIN)

    def test_signup_creates_a_user_role(self):
        self.client.post(reverse('signup'), {
            'first_name': 'Nour', 'username': 'nour', 'email': 'nour@example.com',
            'password1': 'Tr3s-secret!', 'password2': 'Tr3s-secret!',
        })
        self.assertEqual(User.objects.get(username='nour').role, User.Role.USER)


class BackofficeTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', 'admin@example.com', 'Adm1n-pass!', role=User.Role.ADMIN)
        self.member = User.objects.create_user('maya', 'maya@example.com', 'S3cure-pass!')
        Entry.objects.create(author=self.member, title='Journal intime', content='Contenu très privé')

    def test_user_role_is_refused(self):
        self.client.force_login(self.member)
        for name in ('backoffice:dashboard', 'backoffice:user_list', 'backoffice:user_create'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse('backoffice:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_admin_lands_on_backoffice_after_login(self):
        response = self.client.post(reverse('login'), {'username': 'admin', 'password': 'Adm1n-pass!'})
        self.assertRedirects(response, reverse('backoffice:dashboard'))

    def test_user_lands_on_journal_after_login(self):
        response = self.client.post(reverse('login'), {'username': 'maya', 'password': 'S3cure-pass!'})
        self.assertRedirects(response, reverse('journal:dashboard'))

    def test_all_pages_render_for_admin(self):
        self.client.force_login(self.admin)
        urls = [
            reverse('backoffice:dashboard'),
            reverse('backoffice:user_list'),
            reverse('backoffice:user_list') + '?q=maya&statut=actifs&role=user&tri=nom',
            reverse('backoffice:user_list') + '?role=admin',
            reverse('backoffice:user_create'),
            reverse('backoffice:user_detail', args=[self.member.pk]),
            reverse('backoffice:user_update', args=[self.member.pk]),
            reverse('backoffice:user_set_password', args=[self.member.pk]),
            reverse('backoffice:user_delete', args=[self.member.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_journal_content_never_exposed(self):
        self.client.force_login(self.admin)
        for url in (
            reverse('backoffice:dashboard'),
            reverse('backoffice:user_list'),
            reverse('backoffice:user_detail', args=[self.member.pk]),
        ):
            response = self.client.get(url)
            self.assertNotContains(response, 'Journal intime')
            self.assertNotContains(response, 'Contenu très privé')

    def test_admin_cannot_open_member_entries(self):
        self.client.force_login(self.admin)
        entry = Entry.objects.get(author=self.member)
        response = self.client.get(reverse('journal:entry_detail', args=[entry.pk]))
        self.assertRedirects(response, reverse('backoffice:dashboard'))

    def test_admin_only_uses_sidebar_layout(self):
        self.client.force_login(self.admin)
        for name in ('journal:dashboard', 'journal:entry_list', 'journal:memories', 'journal:reminders'):
            self.assertRedirects(self.client.get(reverse(name)), reverse('backoffice:dashboard'))
        for name in ('profile', 'password_change'):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('bo-sidebar', html, name)
            self.assertNotIn('app-navbar', html, name)

    def test_user_only_uses_navbar_layout(self):
        self.client.force_login(self.member)
        for name in ('journal:dashboard', 'profile', 'password_change'):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('app-navbar', html, name)
            self.assertNotIn('bo-sidebar', html, name)

    def test_create_with_role_toggle_and_delete(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('backoffice:user_create'), {
            'username': 'nour', 'email': 'nour@example.com', 'first_name': 'Nour', 'last_name': '',
            'password1': 'Tr3s-secret!', 'password2': 'Tr3s-secret!', 'is_active': 'on', 'role': 'admin',
        })
        nour = User.objects.get(username='nour')
        self.assertRedirects(response, reverse('backoffice:user_detail', args=[nour.pk]))
        self.assertTrue(nour.is_admin)
        self.client.post(reverse('backoffice:user_toggle_active', args=[nour.pk]))
        nour.refresh_from_db()
        self.assertFalse(nour.is_active)
        self.client.post(reverse('backoffice:user_delete', args=[self.member.pk]))
        self.assertFalse(User.objects.filter(pk=self.member.pk).exists())
        self.assertFalse(Entry.objects.exists())

    def test_promote_and_demote(self):
        self.client.force_login(self.admin)
        url = reverse('backoffice:user_set_role', args=[self.member.pk])
        self.client.post(url, {'role': 'admin'})
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_admin)
        self.client.post(url, {'role': 'user'})
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_admin)
        self.client.post(url, {'role': 'pirate'})
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, User.Role.USER)

    def test_admin_cannot_demote_disable_or_delete_self(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('backoffice:user_set_role', args=[self.admin.pk]), {'role': 'user'})
        self.client.post(reverse('backoffice:user_toggle_active', args=[self.admin.pk]))
        self.client.post(reverse('backoffice:user_delete', args=[self.admin.pk]))
        response = self.client.post(reverse('backoffice:user_update', args=[self.admin.pk]), {
            'username': 'admin', 'email': 'admin@example.com', 'first_name': '', 'last_name': '', 'role': 'user',
        })
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_admin)
        self.assertTrue(self.admin.is_active)

    def test_admin_cannot_manage_superuser(self):
        boss = User.objects.create_superuser('boss', 'boss@example.com', 'B0ss-pass!')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('backoffice:user_update', args=[boss.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('backoffice:user_set_role', args=[boss.pk]), {'role': 'user'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('backoffice:user_delete', args=[boss.pk])).status_code, 403)

    def test_duplicate_email_is_rejected(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('backoffice:user_create'), {
            'username': 'autre', 'email': 'MAYA@example.com', 'password1': 'Tr3s-secret!',
            'password2': 'Tr3s-secret!', 'is_active': 'on', 'role': 'user',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='autre').exists())

    def test_invalid_object_id_is_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/gestion/utilisateurs/123/').status_code, 404)
        self.assertEqual(self.client.get('/gestion/utilisateurs/' + 'f' * 24 + '/').status_code, 404)
