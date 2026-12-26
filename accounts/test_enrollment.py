"""Credential ownership regressions with isolated PostgreSQL and in-memory mail."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.core import mail
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.enrollment import complete_enrollment, issue_enrollment
from accounts.models import PendingEnrollment, User
from accounts.security import hash_value


EMAIL = "candidate@example.invalid"
PASSWORD = "OwnerPickedStrong324!"
EARLIER_PASSWORD = "EarlierStrong612!"


def payload(code, password=PASSWORD):
    return {
        "otp": code,
        "full_name": "Sample Candidate",
        "password": password,
        "confirm_password": password,
    }


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EnrollmentTests(TestCase):
    def start(self, client=None, email=EMAIL):
        with self.captureOnCommitCallbacks(execute=True):
            return (client or self.client).post(reverse("accounts:register"), {"email": email})

    def complete(self, code, client=None, password=PASSWORD):
        return (client or self.client).post(
            reverse("accounts:complete_registration"), payload(code, password)
        )

    def latest_code(self):
        return re.search(r"(?<!\d)\d{6}(?!\d)", mail.outbox[-1].body)[0]

    def test_new_account_requires_proof_and_chooses_password_at_completion(self):
        response = self.start(email=EMAIL.upper())
        self.assertRedirects(response, reverse("accounts:complete_registration"))
        code = self.latest_code()
        pending = PendingEnrollment.objects.get(email=EMAIL)
        self.assertEqual(len(pending.code_digest), 64)
        self.assertNotEqual(pending.code_digest, hash_value(code))
        self.assertNotIn(code, list(self.client.session.values()))
        self.assertFalse(User.objects.filter(email=EMAIL).exists())
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(self.complete("wrong"), "Code unavailable")
        for weak in ("password123", "123456789012"):
            self.assertContains(self.complete(code, password=weak), "password")
            self.assertFalse(User.objects.filter(email=EMAIL).exists())
        self.assertRedirects(self.complete(code), "/profiles/?logged_in=1")
        user = User.objects.get(email=EMAIL)
        self.assertTrue(user.is_verified and user.check_password(PASSWORD))
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
        pending.refresh_from_db()
        self.assertEqual(pending.code_digest, "")
        self.assertIsNotNone(pending.consumed_at)

    def test_resume_rotates_context_and_wrong_codes_keep_their_budget(self):
        self.start()
        first = self.latest_code()
        self.complete("wrong")
        other = Client()
        self.start(other)
        self.assertEqual(len(mail.outbox), 1)
        self.assertContains(self.complete(first, other), "Code unavailable")
        pending = PendingEnrollment.objects.get(email=EMAIL)
        self.assertEqual(pending.attempts, 1)
        PendingEnrollment.objects.update(sent_at=timezone.now() - timedelta(seconds=31))
        with self.captureOnCommitCallbacks(execute=True):
            other.post(reverse("accounts:resend_registration"))
        second = self.latest_code()
        self.assertNotEqual(first, second)
        self.assertContains(self.complete(second), "Code unavailable")
        pending.refresh_from_db()
        self.assertEqual(pending.attempts, 1)
        for _ in range(4):
            self.complete("wrong", other)
        self.assertContains(self.complete(second, other), "Code unavailable")
        PendingEnrollment.objects.update(sent_at=timezone.now() - timedelta(seconds=31))
        self.start(other)
        self.assertEqual(len(mail.outbox), 2)
        self.assertFalse(User.objects.exists())

    def test_expired_code_allows_a_fresh_start(self):
        self.start()
        code = self.latest_code()
        PendingEnrollment.objects.update(expires_at=timezone.now())
        self.assertContains(self.complete(code), "Code unavailable")
        self.start()
        code = self.latest_code()
        self.assertRedirects(self.complete(code), "/profiles/?logged_in=1")

    @patch("accounts.enrollment.generate_otp", side_effect=["135790", "246801"])
    def test_code_cannot_cross_email_context(self, _generate):
        self.start()
        first = self.latest_code()
        other = Client()
        self.start(other, "other@example.invalid")
        self.assertContains(self.complete(first, other), "Code unavailable")
        self.assertRedirects(self.complete(first), "/profiles/?logged_in=1")
        self.assertContains(self.complete(self.latest_code(), other, "password123"), "password")
        self.assertEqual(User.objects.count(), 1)

    def test_preexisting_unverified_row_requires_new_owner_password(self):
        user = User.objects.create_user(
            email=EMAIL, password=EARLIER_PASSWORD, is_verified=False,
            otp_purpose="verify_email", otp_code=hash_value("123456"),
            otp_expires_at=timezone.now() + timedelta(minutes=10),
        )
        login = self.client.post(
            reverse("accounts:login"), {"email": EMAIL, "password": EARLIER_PASSWORD}
        )
        self.assertIn("invalid_credentials", login.url)
        session = self.client.session
        session.update({"pending_auth_user_id": user.pk, "otp_purpose": "verify_email"})
        session.save()
        self.assertRedirects(
            self.client.post(reverse("accounts:verify_otp"), {"otp": "123456"}),
            reverse("accounts:login"),
        )
        self.start()
        user.refresh_from_db()
        self.assertFalse(user.is_verified)
        self.assertRedirects(self.complete(self.latest_code()), "/profiles/?logged_in=1")
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.check_password(EARLIER_PASSWORD))
        self.assertIsNone(user.otp_code)

    def test_unverified_reset_cannot_issue_or_consume_a_token(self):
        token = "obsolete-reset-token"
        user = User.objects.create_user(
            email=EMAIL, is_verified=False, reset_token=hash_value(token),
            reset_token_expires_at=timezone.now() + timedelta(minutes=10),
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("accounts:forgot_password"), {"email": EMAIL})
        self.assertEqual(len(mail.outbox), 0)
        response = self.client.post(reverse("accounts:reset_password"), {
            "token": token, "new_password": PASSWORD, "confirm_password": PASSWORD,
        })
        self.assertIn("invalid_reset_token", response.url)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())

    def test_verified_provider_account_created_before_completion_is_untouched(self):
        self.start()
        code = self.latest_code()
        user = User.objects.create_user(email=EMAIL, is_verified=True, google_sub="provider-test")
        self.assertContains(self.complete(code), "Code unavailable")
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.google_sub, "provider-test")

    def test_delivery_failure_leaves_account_uncreated_and_allows_resend(self):
        with patch("accounts.email.EmailMultiAlternatives.send", side_effect=OSError("secret")):
            with self.assertLogs("govmatch.email") as logs:
                self.assertEqual(self.start().status_code, 302)
        self.assertNotIn("secret", str(logs.output))
        self.assertFalse(User.objects.exists())
        PendingEnrollment.objects.update(sent_at=timezone.now() - timedelta(seconds=31))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("accounts:resend_registration"))
        self.assertRedirects(self.complete(self.latest_code()), "/profiles/?logged_in=1")


class EnrollmentConcurrencyTests(TransactionTestCase):
    def race(self, worker):
        barrier = Barrier(2)

        def run(_):
            close_old_connections()
            try:
                barrier.wait(timeout=20)
                return worker()
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, range(2)))

    @patch("accounts.enrollment.send_otp_email")
    def test_concurrent_starts_and_completions_have_one_winner(self, sender):
        starts = self.race(lambda: issue_enrollment(EMAIL))
        generation, = [value for value, _ in starts if value]
        sender.assert_called_once()
        code = sender.call_args.args[1]
        self.assertEqual(PendingEnrollment.objects.count(), 1)

        def complete():
            return complete_enrollment(
                EMAIL, generation, code, full_name="Sample Candidate", password=PASSWORD,
            )

        winners = [user for user in self.race(complete) if user]
        self.assertEqual(len(winners), 1)
        self.assertEqual(User.objects.filter(email=EMAIL, is_verified=True).count(), 1)
        self.assertIsNone(complete())
