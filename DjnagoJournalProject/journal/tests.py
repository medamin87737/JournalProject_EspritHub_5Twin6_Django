import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Entry, Reminder
from .test_bnf import (
    BNFUnitTests,
    BNFIntegrationAndAPITests,
    BNFSecurityOWASPTests,
    BNFRolePermissionsAndURLBypassTests,
    BNFRobustnessAndErrorPagesTests,
)

User = get_user_model()
TINY_GIF = (
    b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,'
    b'\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;'
)
MEDIA_DIR = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA_DIR)
class JournalTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DIR, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user('maya', 'maya@example.com', 'S3cure-pass!', first_name='Maya')
        self.other = User.objects.create_user('sami', 'sami@example.com', 'S3cure-pass!')
        self.client.force_login(self.user)

    def test_public_pages_render(self):
        self.client.logout()
        for name in ('home', 'login', 'signup', 'password_reset'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_private_pages_require_login(self):
        self.client.logout()
        response = self.client.get(reverse('journal:dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('journal:dashboard')}")

    def test_signup_logs_in(self):
        self.client.logout()
        response = self.client.post(reverse('signup'), {
            'first_name': 'Lina', 'username': 'lina', 'email': 'lina@example.com',
            'password1': 'Tr3s-secret!', 'password2': 'Tr3s-secret!',
        })
        self.assertRedirects(response, reverse('journal:dashboard'))
        self.assertTrue(User.objects.filter(username='lina').exists())

    def test_signup_rejects_duplicate_email(self):
        self.client.logout()
        response = self.client.post(reverse('signup'), {
            'first_name': 'X', 'username': 'x', 'email': 'MAYA@example.com',
            'password1': 'Tr3s-secret!', 'password2': 'Tr3s-secret!',
        })
        self.assertContains(response, 'Un compte utilise déjà cette adresse e-mail.')

    def test_login_with_email(self):
        self.client.logout()
        response = self.client.post(reverse('login'), {'username': 'maya@example.com', 'password': 'S3cure-pass!'})
        self.assertRedirects(response, reverse('journal:dashboard'))

    def test_login_error_message(self):
        self.client.logout()
        response = self.client.post(reverse('login'), {'username': 'maya', 'password': 'wrong'})
        self.assertContains(response, 'Identifiant ou mot de passe incorrect')

    def test_password_reset_sends_email(self):
        self.client.logout()
        response = self.client.post(reverse('password_reset'), {'email': 'maya@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/compte/mot-de-passe/reinitialiser/', mail.outbox[0].body)

    def test_empty_states_render(self):
        for name in ('journal:dashboard', 'journal:entry_list', 'journal:memories', 'journal:insights',
                     'journal:reminders', 'journal:entry_create', 'profile', 'password_change'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_entry_lifecycle(self):
        response = self.client.post(reverse('journal:entry_create'), {
            'title': 'Un dimanche', 'entry_date': timezone.localdate().isoformat(), 'mood': 'paisible',
            'content': 'Le soleil passait entre les arbres.', 'location': 'Sidi Bou Saïd',
            'tags_input': 'famille, gratitude', 'categorie': 'famille',
        })
        entry = Entry.objects.get(title='Un dimanche')
        self.assertRedirects(response, entry.get_absolute_url())
        self.assertEqual(entry.tag_list, ['famille', 'gratitude'])
        self.assertEqual(entry.categorie, 'famille')

        for name in ('journal:dashboard', 'journal:entry_list', 'journal:memories', 'journal:insights',
                     'journal:calendar', 'journal:year_ago', 'journal:notifications'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertContains(self.client.get(reverse('journal:entry_list'), {'q': 'soleil'}), 'Un dimanche')
        self.assertNotContains(self.client.get(reverse('journal:entry_list'), {'humeur': 'difficile'}), 'Un dimanche')
        self.assertContains(self.client.get(reverse('journal:insights'), {'periode': 'tout'}), 'Paisible')

        response = self.client.post(reverse('journal:entry_update', args=[entry.pk]), {
            'title': 'Un beau dimanche', 'entry_date': entry.entry_date.isoformat(), 'content': 'Modifié.',
            'categorie': 'personnel', 'tags_input': 'famille',
        })
        self.assertRedirects(response, entry.get_absolute_url())
        entry.refresh_from_db()
        self.assertEqual(entry.title, 'Un beau dimanche')

        self.assertEqual(self.client.get(reverse('journal:entry_delete', args=[entry.pk])).status_code, 200)
        self.assertRedirects(self.client.post(reverse('journal:entry_delete', args=[entry.pk])), reverse('journal:entry_list'))
        self.assertFalse(Entry.objects.filter(pk=entry.pk).exists())

    def test_entry_requires_text_or_audio(self):
        response = self.client.post(reverse('journal:entry_create'), {
            'title': 'Vide', 'entry_date': timezone.localdate().isoformat(),
        })
        self.assertContains(response, 'Ajoutez un texte ou une note vocale')
        self.assertFalse(Entry.objects.exists())

    def test_media_is_private(self):
        self.client.post(reverse('journal:entry_create'), {
            'title': 'Photo', 'entry_date': timezone.localdate().isoformat(), 'content': 'Avec photo',
            'photo': SimpleUploadedFile('p.gif', TINY_GIF, content_type='image/gif'),
            'audio': SimpleUploadedFile('n.webm', b'webmdata', content_type='audio/webm'),
        })
        entry = Entry.objects.get(title='Photo')
        photo_url = reverse('journal:entry_media', args=[entry.pk, 'photo'])
        response = self.client.get(photo_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/gif')
        response.close()
        self.assertEqual(self.client.get(reverse('journal:entry_media', args=[entry.pk, 'audio'])).status_code, 200)
        self.assertContains(self.client.get(reverse('journal:memories')), photo_url)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(photo_url).status_code, 404)
        self.assertEqual(self.client.get(entry.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post(reverse('journal:entry_delete', args=[entry.pk])).status_code, 404)

    def test_remove_photo_on_edit(self):
        entry = Entry.objects.create(author=self.user, title='T', content='c',
                                     photo=SimpleUploadedFile('p.gif', TINY_GIF))
        self.client.post(reverse('journal:entry_update', args=[entry.pk]), {
            'title': 'T', 'entry_date': entry.entry_date.isoformat(), 'content': 'c', 'remove_photo': 'on',
        })
        entry.refresh_from_db()
        self.assertFalse(entry.photo)

    def test_rejects_wrong_photo_extension(self):
        response = self.client.post(reverse('journal:entry_create'), {
            'title': 'X', 'entry_date': timezone.localdate().isoformat(), 'content': 'x',
            'photo': SimpleUploadedFile('doc.exe', b'MZ', content_type='application/octet-stream'),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Entry.objects.exists())

    def test_on_this_day_and_streak(self):
        today = timezone.localdate()
        Entry.objects.create(author=self.user, title="Aujourd'hui", content='a', entry_date=today)
        Entry.objects.create(author=self.user, title='Hier', content='b', entry_date=today - timedelta(days=1))
        Entry.objects.create(author=self.user, title='Il y a un an', content='c',
                             entry_date=today.replace(year=today.year - 1))
        response = self.client.get(reverse('journal:dashboard'))
        self.assertEqual(response.context['streak'], 2)
        self.assertEqual(response.context['on_this_day'].title, 'Il y a un an')

    def test_reminders(self):
        when = (timezone.localtime() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        self.assertRedirects(
            self.client.post(reverse('journal:reminders'), {'form': 'ponctuel', 'title': 'Écrire', 'remind_at': when}),
            reverse('journal:reminders'),
        )
        reminder = Reminder.objects.get(title='Écrire')
        self.client.post(reverse('journal:reminder_toggle', args=[reminder.pk]), {'next': 'https://evil.example'})
        reminder.refresh_from_db()
        self.assertTrue(reminder.done)
        self.assertEqual(self.client.get(reverse('journal:reminder_update', args=[reminder.pk])).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('journal:reminder_delete', args=[reminder.pk])).status_code, 404)
        self.client.force_login(self.user)
        self.client.post(reverse('journal:reminder_delete', args=[reminder.pk]))
        self.assertFalse(Reminder.objects.exists())

        self.assertRedirects(
            self.client.post(reverse('journal:reminders'), {'form': 'quotidien', 'heure': '21:00', 'actif': 'on'}),
            reverse('journal:reminders'),
        )
        from .models import Rappel
        self.assertTrue(Rappel.objects.get(owner=self.user).actif)

    def test_pin_lock_and_notifications(self):
        from .models import Notification
        from .services import NotificationService

        entry = Entry.objects.create(author=self.user, title='Secret', content='contenu-confidentiel-xyz')
        entry.set_pin('1234')
        entry.save(update_fields=['pin_hash', 'est_verrouillee'])
        entry.refresh_from_db()
        self.assertTrue(entry.est_verrouillee)
        response = self.client.get(reverse('journal:entry_detail', args=[entry.pk]))
        self.assertContains(response, 'protégée')
        self.assertNotContains(response, 'contenu-confidentiel-xyz')
        self.assertEqual(
            self.client.post(reverse('journal:entry_detail', args=[entry.pk]), {'pin': '0000'}).status_code, 200
        )
        response = self.client.post(reverse('journal:entry_detail', args=[entry.pk]), {'pin': '1234'})
        self.assertRedirects(response, entry.get_absolute_url())
        self.assertContains(self.client.get(entry.get_absolute_url()), 'contenu-confidentiel-xyz')

        NotificationService.envoyer(self.user, 'rappel', 'Écrivez aujourd’hui')
        self.assertEqual(Notification.objects.filter(recipient=self.user, lue=False).count(), 1)
        self.assertEqual(self.client.get(reverse('journal:notifications')).status_code, 200)
        notif = Notification.objects.get(recipient=self.user)
        self.client.post(reverse('journal:notification_read', args=[notif.pk]))
        notif.refresh_from_db()
        self.assertTrue(notif.lue)

    def test_profile_update_and_export(self):
        response = self.client.post(reverse('profile'), {'first_name': 'Maya', 'last_name': 'Amrani', 'email': 'maya@example.com'})
        self.assertRedirects(response, reverse('profile'))
        Entry.objects.create(author=self.user, title='Export', content='texte')
        Entry.objects.create(author=self.other, title='Secret', content='x')
        response = self.client.get(reverse('journal:export'))
        body = response.content.decode('utf-8')
        self.assertIn('Export', body)
        self.assertNotIn('Secret', body)

    def _jpeg(self, color=(30, 90, 180)):
        import io
        from PIL import Image

        buf = io.BytesIO()
        Image.new('RGB', (400, 300), color).save(buf, format='JPEG')
        return buf.getvalue()

    def test_module5_photos_consent_grouping_and_albums(self):
        from . import photo_service
        from .models import Album, Personne, Photo, VisageDetecte

        hub = reverse('journal:photo_hub')
        self.assertEqual(self.client.get(hub).status_code, 200)
        self.assertContains(self.client.get(hub), 'reconnaissance faciale')

        upload = self.client.post(
            reverse('journal:photo_upload'),
            {
                'titre': 'Soirée',
                'image': SimpleUploadedFile('soir.jpg', self._jpeg(), content_type='image/jpeg'),
            },
        )
        photo = Photo.objects.get(author=self.user, titre='Soirée')
        self.assertTrue(photo.image)
        self.assertTrue(photo.miniature)
        self.assertRedirects(upload, photo.get_absolute_url())
        self.assertContains(self.client.get(photo.get_absolute_url()), 'Activez le consentement')

        self.client.post(reverse('journal:photo_consent'), {'consentement': '1'})
        self.user.refresh_from_db()
        self.assertTrue(self.user.consentement_reconnaissance_faciale)

        vec_a = photo_service._l2_normalize([1.0] + [0.0] * 127)
        vec_b = photo_service._l2_normalize([0.95, 0.05] + [0.0] * 126)
        vec_far = photo_service._l2_normalize([0.0] * 127 + [1.0])
        ami = Personne.objects.create(
            author=self.user, nom='Amine', relation=Personne.Relation.AMI, encoding_ref=vec_a
        )
        self.assertEqual(photo_service.suggest_personne(vec_b, self.user).pk, ami.pk)
        self.assertIsNone(photo_service.suggest_personne(vec_far, self.user))

        visage = VisageDetecte.objects.create(
            photo=photo, encoding=vec_b, x=10, y=10, largeur=20, hauteur=25
        )
        self.client.post(reverse('journal:visage_nommer', args=[visage.pk]), {'nom': 'Amine'})
        visage.refresh_from_db()
        self.assertEqual(visage.personne_id, ami.pk)
        self.assertEqual(visage.statut, VisageDetecte.Statut.VALIDE)
        album = Album.objects.get(author=self.user, personne=ami, est_auto=True)
        self.assertTrue(album.titre.startswith('Photos avec'))

        self.client.post(reverse('journal:visage_valider', args=[visage.pk]))
        self.client.post(reverse('journal:personne_delete_biometrie', args=[ami.pk]))
        ami.refresh_from_db()
        self.assertEqual(ami.encoding_ref, [])

        cible = Personne.objects.create(author=self.user, nom='Famille')
        self.client.post(reverse('journal:personne_merge', args=[ami.pk]), {'cible': str(cible.pk)})
        self.assertFalse(Personne.objects.filter(pk=ami.pk).exists())
        self.assertTrue(Personne.objects.filter(pk=cible.pk).exists())
        self.assertEqual(self.client.get(reverse('journal:album_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('journal:personne_list')).status_code, 200)

        vacances = Album.objects.create(author=self.user, titre='Vacances')
        saved = self.client.post(
            reverse('journal:photo_update_meta', args=[photo.pk]),
            {'titre': 'Soirée', 'album': str(vacances.pk)},
        )
        self.assertRedirects(saved, vacances.get_absolute_url())
        album_page = self.client.get(vacances.get_absolute_url())
        self.assertContains(album_page, 'Vacances')
        self.assertContains(album_page, 'photos-tile')
        self.assertContains(self.client.get(reverse('journal:album_list')), 'gp-album')

    def test_face_detector_drops_false_positives(self):
        import numpy as np

        from . import photo_service

        cv2, _ = photo_service._require_cv()
        # Grille type fenêtre — l’ancien Haar profil y voyait plusieurs « visages ».
        grid = np.full((640, 800, 3), 170, dtype=np.uint8)
        grid[:, ::36] = 40
        grid[::36, :] = 40
        self.assertEqual(photo_service._detect_faces_cv(grid), [])

        img = np.random.randint(30, 90, (400, 500, 3), dtype=np.uint8)
        img[40:240, 30:210] = np.random.randint(70, 200, (200, 180, 3), dtype=np.uint8)
        img[50:240, 260:430] = np.random.randint(70, 200, (190, 170, 3), dtype=np.uint8)
        boxes = [
            {'x': 30, 'y': 40, 'w': 180, 'h': 200, 'score': 0.93},
            {'x': 260, 'y': 50, 'w': 170, 'h': 190, 'score': 0.91},
            {'x': 8, 'y': 8, 'w': 22, 'h': 24, 'score': 0.4},
            {'x': 400, 'y': 10, 'w': 18, 'h': 20, 'score': 0.35},
            {'x': 100, 'y': 300, 'w': 16, 'h': 18, 'score': 0.3},
            {'x': 200, 'y': 20, 'w': 25, 'h': 70, 'score': 0.5},
        ]
        kept = photo_service._filter_detected_faces(img, boxes)
        self.assertEqual(len(kept), 2)
        self.assertTrue(photo_service.YUNET_MODEL.exists())
        self.assertGreater(photo_service.YUNET_MODEL.stat().st_size, 100000)

        from .models import Personne

        marwa_vec = photo_service._l2_normalize([1.0] + [0.0] * 127)
        habiba_vec = photo_service._l2_normalize([0.0] * 127 + [1.0])
        Personne.objects.create(author=self.user, nom='Marwa', encoding_ref=marwa_vec)
        Personne.objects.create(author=self.user, nom='Habiba', encoding_ref=habiba_vec)
        q_m = photo_service._l2_normalize([0.99, 0.01] + [0.0] * 126)
        q_h = photo_service._l2_normalize([0.0] * 126 + [0.01, 0.99])
        assigned = photo_service.match_encodings_to_personnes([q_m, q_h], self.user)
        names = sorted(a[0].nom for a in assigned if a)
        self.assertEqual(names, ['Habiba', 'Marwa'])
        dup = photo_service.match_encodings_to_personnes([q_m, q_m], self.user)
        got = [a[0].nom if a else None for a in dup]
        self.assertEqual(got.count('Marwa'), 1)
        self.assertEqual(got.count(None), 1)
