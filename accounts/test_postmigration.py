"""Real request/session flow with synthetic migrated credentials, never real users."""

from datetime import date

from django.conf import settings
from django.core import mail
from django.contrib.auth.hashers import identify_hasher
from django.test import Client, TestCase, override_settings

from accounts.hashers import GovMatchLegacyPasswordHasher
from accounts.models import Profile, User, UserSession
from accounts.security import hash_value


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MigratedCredentialSessionTests(TestCase):
    def test_controlled_legacy_login_rotation_logout_and_other_owner_isolation(self):
        password = "Controlled Migration Password 124!"
        encoded = GovMatchLegacyPasswordHasher().encode(password, "a" * 32)
        user = User.objects.create(
            email="migrated-controlled@example.invalid", username="controlled-legacy",
            password=encoded, is_verified=True,
        )
        other = User.objects.create_user(email="other-owner@example.invalid", password=None)
        Profile.objects.create(user=other, dob=date(2000, 1, 1), full_name="Private Other")
        Profile.objects.create(user=user, dob=date(2001, 1, 1), full_name="Controlled Own")
        session = self.client.session
        session["controlled_before_login"] = True
        session.save()
        old_key = session.session_key
        bad = self.client.post("/auth/login", {"email": user.email, "password": "Wrong"})
        self.assertIn("invalid_credentials", bad.url)
        user.refresh_from_db()
        self.assertEqual(user.password, encoded)
        self.assertEqual(UserSession.objects.count(), 0)
        good = self.client.post("/auth/login", {"email": user.email, "password": password})
        self.assertEqual(good.status_code, 302)
        self.assertNotEqual(self.client.session.session_key, old_key)
        user.refresh_from_db()
        self.assertEqual(identify_hasher(user.password).algorithm, "pbkdf2_sha256")
        record = UserSession.objects.get(user=user, is_active=True)
        self.assertEqual(record.session_token, hash_value(self.client.session["session_token"]))
        response = self.client.get("/profiles/json/")
        self.assertEqual(response.json()["profile"]["full_name"], "Controlled Own")
        self.assertNotContains(response, "Private Other")
        stolen = Client()
        stolen.cookies[settings.SESSION_COOKIE_NAME] = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.assertEqual(self.client.post("/auth/logout").status_code, 302)
        record.refresh_from_db()
        self.assertFalse(record.is_active)
        self.assertEqual(stolen.get("/profiles/json/").status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 0)
