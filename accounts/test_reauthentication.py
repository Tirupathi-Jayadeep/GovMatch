"""Sensitive changes require fresh, action-bound proof on the owning device."""

import re

from django.conf import settings
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import SensitiveActionChallenge, User


PASSWORD = "FixtureStrong933!"
NEW_PASSWORD = "OwnerSelected489!"


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class FreshConfirmationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.invalid", password=PASSWORD)
        self.client.force_login(self.user)

    def issue(self, action, **fields):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("accounts:request_sensitive_code"), {
                "confirmation_action": action, **fields,
            })
        self.assertIn("confirmation_sent", response.url)
        return self.latest_code()

    def latest_code(self):
        return re.search(r"(?<!\d)\d{6}(?!\d)", mail.outbox[-1].body)[0]

    def test_session_without_password_cannot_make_sensitive_changes(self):
        for action, data in (
            ("request_email_change", {"new_email": "other@example.invalid"}),
            ("toggle_2fa", {}),
            ("delete_account", {"confirm": "DELETE"}),
            ("change_password", {
                "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD,
            }),
        ):
            with self.subTest(action=action):
                response = self.client.post(reverse(f"accounts:{action}"), data)
                self.assertIn("invalid_current_password", response.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "owner@example.invalid")
        self.assertFalse(self.user.two_factor_enabled)
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_email_change_verifies_new_mailbox_and_notifies_old_one(self):
        other = Client()
        other.force_login(self.user)
        old_cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("accounts:request_email_change"), {
                "new_email": "new@example.invalid", "current_password": PASSWORD,
            })
        self.assertEqual(mail.outbox[-1].to, ["new@example.invalid"])
        code = self.latest_code()
        denied = other.post(reverse("accounts:verify_email_change"), {"otp": code})
        self.assertIn("session_expired", denied.url)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("accounts:verify_email_change"), {"otp": code})
        self.assertIn("email_changed_success", response.url)
        self.assertEqual(mail.outbox[-1].to, ["owner@example.invalid"])
        self.assertNotIn(code, mail.outbox[-1].body)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.invalid")
        self.assertEqual(other.get(reverse("accounts:settings")).status_code, 302)
        stale = Client()
        stale.cookies[settings.SESSION_COOKIE_NAME] = old_cookie
        self.assertEqual(stale.get(reverse("accounts:settings")).status_code, 302)
        self.assertEqual(self.client.get(reverse("accounts:settings")).status_code, 200)

    def test_mfa_proof_cannot_cross_actions_or_devices(self):
        self.user.two_factor_enabled = True
        self.user.save(update_fields=["two_factor_enabled"])
        code = self.issue("toggle_2fa")
        data = {"current_password": PASSWORD, "current_email_code": code}
        other = Client()
        other.force_login(self.user)
        wrong_device = other.post(reverse("accounts:toggle_2fa"), data)
        self.assertIn("fresh_confirmation_required", wrong_device.url)
        wrong_action = self.client.post(reverse("accounts:delete_account"), {
            **data, "confirm": "DELETE",
        })
        self.assertIn("fresh_confirmation_required", wrong_action.url)
        response = self.client.post(reverse("accounts:toggle_2fa"), data)
        self.assertIn("2fa_disabled", response.url)
        self.assertEqual(SensitiveActionChallenge.objects.get(user=self.user).code_digest, "")

    def test_passwordless_account_needs_current_mailbox_and_expired_code_fails(self):
        self.user.set_unusable_password()
        self.user.google_sub = "fixture-google"
        self.user.save(update_fields=["password", "google_sub"])
        self.client.force_login(self.user)
        code = self.issue("change_password")
        SensitiveActionChallenge.objects.update(expires_at=timezone.now())
        data = {"new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
        response = self.client.post(reverse("accounts:change_password"), {
            **data, "current_email_code": code,
        })
        self.assertIn("fresh_confirmation_required", response.url)
        self.user.refresh_from_db()
        self.assertFalse(self.user.has_usable_password())
        response = self.client.post(reverse("accounts:change_password"), {
            **data, "current_email_code": self.issue("change_password"),
        })
        self.assertIn("password_updated_success", response.url)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
