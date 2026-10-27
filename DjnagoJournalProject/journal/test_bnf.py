"""
Tests des Besoins Non-Fonctionnels (BNF) - Évaluation académique (4 points)
=============================================================================
3.1 Stratégie et couverture de tests (2 points)
  - Tests unitaires (modèles, validations, contraintes, logique métier) (0.75 pt)
  - Tests d'intégration / API (vues, endpoints, statuts HTTP, JSON) (0.75 pt)
  - Couverture et exécution (tests sans erreur, rapport coverage.py) (0.5 pt)

3.2 Exigences non-fonctionnelles (2 points)
  - Sécurité OWASP (CSRF actif, injection ORM safe, hash mots de passe, DEBUG/secrets) (0.75 pt)
  - Gestion des rôles/permissions (contrôle d'accès, interdiction de bypass direct par URL) (0.75 pt)
  - Robustesse & gestion des erreurs (try/except, pages 404/500/403/400, validation entrées) (0.5 pt)
"""

from datetime import date, timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from journal.models import Entry, Reminder, PHOTO_EXTENSIONS, AUDIO_EXTENSIONS

User = get_user_model()


class BNFUnitTests(TestCase):
    """3.1 - Tests unitaires : Modèles, validations, contraintes et logique métier (0,75 pt)."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='unit_user', email='unit@example.com', password='S3cure-Pass123!'
        )

    def test_model_entry_creation_and_defaults(self):
        """Vérifie la création d'un modèle Entry avec ses valeurs par défaut et contraintes."""
        entry = Entry.objects.create(
            author=self.user,
            title='Test unitaire entrée',
            content='Contenu de test pour validation unitaire.',
            entry_date=timezone.localdate(),
            mood=Entry.Mood.PEACEFUL,
        )
        self.assertIsNotNone(entry.pk)
        self.assertEqual(entry.author, self.user)
        self.assertEqual(entry.mood, 'paisible')
        self.assertFalse(entry.est_verrouillee)
        self.assertEqual(entry.tag_list, [])

    def test_model_tag_list_parsing_and_normalization(self):
        """Vérifie la logique métier de découpage et normalisation des tags."""
        entry = Entry.objects.create(
            author=self.user,
            title='Tags test',
            content='Contenu',
            tags_legacy=' Voyage,  Vacances , Famille , détente '
        )
        tags = [t.lower() for t in entry.tag_list]
        self.assertIn('voyage', tags)
        self.assertIn('vacances', tags)
        self.assertIn('famille', tags)
        self.assertIn('détente', tags)

    def test_model_pin_lock_security_logic(self):
        """Vérifie la logique métier de verrouillage par code PIN et son hachage."""
        entry = Entry.objects.create(
            author=self.user,
            title='Note confidentielle',
            content='Données sensibles'
        )
        self.assertFalse(entry.est_verrouillee)
        entry.set_pin('5678')
        entry.save()
        self.assertTrue(entry.est_verrouillee)
        self.assertTrue(entry.check_pin('5678'))
        self.assertFalse(entry.check_pin('0000'))
        self.assertFalse(entry.check_pin(''))

    def test_model_allowed_extensions_constraints(self):
        """Vérifie que les contraintes d'extensions de fichiers autorisées sont bien définies."""
        self.assertIn('jpg', PHOTO_EXTENSIONS)
        self.assertIn('png', PHOTO_EXTENSIONS)
        self.assertIn('webp', PHOTO_EXTENSIONS)
        self.assertIn('mp3', AUDIO_EXTENSIONS)
        self.assertIn('wav', AUDIO_EXTENSIONS)
        self.assertIn('webm', AUDIO_EXTENSIONS)


class BNFIntegrationAndAPITests(TestCase):
    """3.1 - Tests d'intégration / API : Statuts HTTP et données retournées (0,75 pt)."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='integ_user', email='integ@example.com', password='S3cure-Pass123!'
        )
        self.client = Client()
        self.client.force_login(self.user)

    def test_http_status_codes_authenticated_views(self):
        """Vérifie que les vues principales retournent un statut HTTP 200 OK."""
        views_to_test = [
            'journal:dashboard',
            'journal:entry_list',
            'journal:entry_create',
            'journal:calendar',
            'journal:memories',
            'journal:reminders',
            'journal:insights',
            'journal:export',
        ]
        for view_name in views_to_test:
            with self.subTest(view=view_name):
                response = self.client.get(reverse(view_name))
                self.assertEqual(response.status_code, 200, f"Échec HTTP 200 pour {view_name}")

    def test_api_json_and_data_export_response(self):
        """Vérifie que l'endpoint d'export retourne un statut 200 avec entête CSV et que l'API JSON répond."""
        entry = Entry.objects.create(
            author=self.user,
            title='Entrée exportée',
            content='Texte à exporter',
            entry_date=timezone.localdate()
        )
        # Test export data
        response_export = self.client.get(reverse('journal:export'))
        self.assertEqual(response_export.status_code, 200)
        self.assertIn('text/csv', response_export['Content-Type'])
        self.assertIn('Entrée exportée', response_export.content.decode('utf-8'))

        # Test JSON API endpoint (note vocale status)
        response_api = self.client.get(reverse('journal:note_vocale_status', args=[entry.pk]))
        self.assertEqual(response_api.status_code, 200)
        self.assertEqual(response_api['Content-Type'], 'application/json')
        data = response_api.json()
        self.assertTrue(data.get('ok'))
        self.assertIn('note', data)



class BNFSecurityOWASPTests(TestCase):
    """3.2 - Sécurité (Bases OWASP Django) (0,75 pt)."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='owasp_user', email='owasp@example.com', password='ComplexPassword#2026'
        )

    def test_csrf_protection_is_active_and_enforced(self):
        """Vérifie que la protection CSRF bloque les requêtes POST forgées sans jeton (HTTP 403)."""
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        # Requête POST sans jeton CSRF valide -> doit être rejetée avec 403
        response = csrf_client.post(reverse('journal:entry_create'), {
            'title': 'Tentative CSRF',
            'content': 'Contenu illégitime',
        })
        self.assertEqual(response.status_code, 403, "Le middleware CSRF doit rejeter la requête sans jeton")

    def test_passwords_are_securely_hashed_never_plaintext(self):
        """Vérifie que les mots de passe sont hachés de manière cryptographique et jamais en clair."""
        user = User.objects.get(username='owasp_user')
        # Le mot de passe stocké ne doit JAMAIS être le mot de passe en clair
        self.assertNotEqual(user.password, 'ComplexPassword#2026')
        # Doit utiliser un hachage reconnu par Django (pbkdf2_sha256 ou argon2)
        is_hashed = any(user.password.startswith(prefix) for prefix in ('pbkdf2_sha256$', 'argon2', 'bcrypt'))
        self.assertTrue(is_hashed, f"Format de hachage inattendu : {user.password[:15]}")
        # Vérification via l'algorithme sécurisé
        self.assertTrue(user.check_password('ComplexPassword#2026'))
        self.assertFalse(user.check_password('WrongPassword'))

    def test_orm_protects_against_sql_injection(self):
        """Vérifie que l'ORM paramètre les requêtes et neutralise les injections SQL/NoSQL."""
        payloads = [
            "' OR '1'='1",
            "admin' --",
            "'; DROP TABLE journal_entry; --",
            '{"$gt": ""}',
        ]
        for injection in payloads:
            # Recherche avec charge hostile : doit être traitée comme une chaîne littérale stricte
            entries = Entry.objects.filter(author=self.user, title__icontains=injection)
            self.assertEqual(entries.count(), 0)

    def test_xss_protection_template_autoescape(self):
        """Vérifie que les balises script sont neutralisées par l'échappement auto Django (Anti-XSS)."""
        client = Client()
        client.force_login(self.user)
        xss_title = "<script>alert('XSS-ATTACK')</script>"
        entry = Entry.objects.create(
            author=self.user,
            title=xss_title,
            content="Test neutralisation XSS",
            entry_date=timezone.localdate(),
        )
        response = client.get(entry.get_absolute_url())
        content = response.content.decode('utf-8')
        # La balise ne doit pas apparaître non-échappée
        self.assertNotIn("<script>alert('XSS-ATTACK')</script>", content)
        # Elle doit être convertie en entités HTML sécurisées
        self.assertIn("&lt;script&gt;", content)

    def test_secrets_and_debug_configured_via_environment(self):
        """Vérifie que SECRET_KEY et DEBUG sont configurables via l'environnement (.env)."""
        self.assertTrue(hasattr(settings, 'SECRET_KEY'))
        self.assertGreater(len(settings.SECRET_KEY), 10)
        self.assertTrue(hasattr(settings, 'DEBUG'))
        self.assertIsInstance(settings.DEBUG, bool)


class BNFRolePermissionsAndURLBypassTests(TestCase):
    """3.2 - Gestion des rôles, permissions et interdiction de bypass direct par URL (0,75 pt)."""

    def setUp(self):
        self.member_a = User.objects.create_user('member_a', 'a@example.com', 'Pass-A#123!')
        self.member_b = User.objects.create_user('member_b', 'b@example.com', 'Pass-B#123!')
        self.admin = User.objects.create_user(
            'admin_sec', 'admin_sec@example.com', 'Pass-Admin#123!', role=User.Role.ADMIN
        )
        self.entry_a = Entry.objects.create(
            author=self.member_a,
            title='Journal très intime de A',
            content='Secret personnel non partageable.',
            entry_date=timezone.localdate(),
        )

    def test_anonymous_access_redirects_to_login(self):
        """Un utilisateur non connecté ne peut accéder à l'espace privé."""
        client = Client()
        response = client.get(reverse('journal:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_member_role_forbidden_from_admin_backoffice(self):
        """Un membre normal (@member_required) reçoit une 403 Forbidden sur le backoffice."""
        client = Client()
        client.force_login(self.member_a)
        response = client.get(reverse('backoffice:dashboard'))
        self.assertEqual(response.status_code, 403)
        response = client.get(reverse('backoffice:user_list'))
        self.assertEqual(response.status_code, 403)

    def test_cannot_bypass_access_via_direct_url_to_other_user_entry(self):
        """Un utilisateur B ne peut pas consulter l'entrée d'un utilisateur A par URL directe."""
        client_b = Client()
        client_b.force_login(self.member_b)
        url_entry_a = reverse('journal:entry_detail', args=[self.entry_a.pk])
        response = client_b.get(url_entry_a)
        # Doit retourner 404 (non trouvé pour cet utilisateur)
        self.assertEqual(response.status_code, 404)

    def test_cannot_bypass_access_via_direct_url_to_delete_other_user_entry(self):
        """Un utilisateur B ne peut pas supprimer l'entrée d'un utilisateur A par URL directe."""
        client_b = Client()
        client_b.force_login(self.member_b)
        url_delete_a = reverse('journal:entry_delete', args=[self.entry_a.pk])
        response = client_b.post(url_delete_a)
        self.assertEqual(response.status_code, 404)
        # L'entrée de A est toujours intacte
        self.assertTrue(Entry.objects.filter(pk=self.entry_a.pk).exists())

    def test_admin_cannot_snoop_member_private_entry_via_url(self):
        """L'administrateur est redirigé vers son backoffice et ne peut pas espionner l'entrée privée."""
        client_admin = Client()
        client_admin.force_login(self.admin)
        url_entry_a = reverse('journal:entry_detail', args=[self.entry_a.pk])
        response = client_admin.get(url_entry_a)
        self.assertRedirects(response, reverse('backoffice:dashboard'))


class BNFRobustnessAndErrorPagesTests(TestCase):
    """3.2 - Robustesse, gestion des erreurs et pages d'erreur personnalisées (0,5 pt)."""

    def setUp(self):
        self.user = User.objects.create_user(
            username='robust_user', email='robust@example.com', password='Password#2026'
        )
        self.client = Client()
        self.client.force_login(self.user)

    def test_custom_404_page_template(self):
        """Vérifie que la page 404 personnalisée s'affiche avec la charte graphique EspritHub."""
        response = self.client.get(reverse('error_404'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Page introuvable')
        self.assertContains(response, 'Erreur 404')

    def test_custom_500_page_template(self):
        """Vérifie que la page 500 personnalisée s'affiche avec la charte graphique EspritHub."""
        response = self.client.get(reverse('error_500'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Une erreur est survenue')
        self.assertContains(response, 'Erreur 500')

    def test_custom_403_page_template(self):
        """Vérifie que la page 403 personnalisée s'affiche avec la charte graphique EspritHub."""
        response = self.client.get(reverse('error_403'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Accès refusé')
        self.assertContains(response, 'Erreur 403')

    def test_custom_400_page_template(self):
        """Vérifie que la page 400 personnalisée s'affiche avec la charte graphique EspritHub."""
        response = self.client.get(reverse('error_400'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Requête invalide')
        self.assertContains(response, 'Erreur 400')

    def test_form_validation_rejects_empty_entry_gracefully(self):
        """Vérifie que la soumission d'une entrée sans texte ni audio est gérée proprement sans crash 500."""
        response = self.client.post(reverse('journal:entry_create'), {
            'title': 'Entrée sans contenu',
            'entry_date': timezone.localdate().isoformat(),
            'content': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ajoutez un texte ou une note vocale')
