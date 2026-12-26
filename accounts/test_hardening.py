"""Phase 9 authentication boundary and PostgreSQL concurrency regressions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import Mock, patch

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.db import DatabaseError, IntegrityError, close_old_connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.challenges import consume_challenge, issue_challenge
from accounts.forms import ChangePasswordForm, ResetPasswordForm
from accounts.models import AuthThrottleBucket, User, UserSession
from accounts.security import hash_value
from accounts.throttling import DatabaseRateLimiter


class AuthenticationHardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            email="security@example.invalid", password="RandomStrong3245!", is_verified=True
        )

    def test_existing_registration_keeps_recovery_email_without_pending_login_access(self):
        with patch("accounts.views.send_password_reset_email") as sender:
            response = self.client.post(
                "/auth/register",
                {
                    "email": self.user.email,
                    "full_name": "Existing Candidate",
                    "password": "DifferentStrong324!",
                    "confirm_password": "DifferentStrong324!",
                },
            )
        self.assertEqual(response.url, "/auth/register/complete")
        sender.assert_called_once_with(self.user.email, "http://testserver/auth/forgot-password")
        self.assertNotIn("pending_auth_user_id", self.client.session)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("RandomStrong3245!"))

    def test_email_change_code_cannot_verify_another_sessions_destination(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["pending_email"] = "attacker@example.invalid"
        session.save()
        _, code, _ = issue_challenge(self.user.pk, "email_change", target="proven@example.invalid")
        response = self.client.post(reverse("accounts:verify_email_change"), {"otp": code})
        self.assertIn("session_expired", response.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "security@example.invalid")
        self.assertEqual(
            consume_challenge(self.user.pk, code, "email_change", target="proven@example.invalid")[
                1
            ],
            "verified",
        )

    def test_reissuing_login_or_registration_cannot_reset_live_attempt_cap(self):
        _, code, _ = issue_challenge(self.user.pk, "2fa")
        for _ in range(5):
            consume_challenge(self.user.pk, "invalid", "2fa")
        User.objects.filter(pk=self.user.pk).update(
            otp_last_sent_at=timezone.now() - timedelta(minutes=1)
        )
        for purpose in ("2fa", "email_change"):
            self.assertEqual(issue_challenge(self.user.pk, purpose)[2], "max_attempts")
        self.assertEqual(consume_challenge(self.user.pk, code, "2fa")[1], "max_attempts")

    def test_cooldown_and_expiry_are_read_from_locked_current_row(self):
        user, _, _ = issue_challenge(self.user.pk, "2fa")
        self.assertEqual(issue_challenge(user.pk, "2fa")[2], "cooldown")
        User.objects.filter(pk=user.pk).update(
            otp_last_sent_at=timezone.now() - timedelta(minutes=1), otp_attempts=3
        )
        updated, code, _ = issue_challenge(user.pk, "2fa")
        self.assertEqual(updated.otp_expires_at, user.otp_expires_at)
        self.assertEqual(updated.otp_attempts, 3)
        User.objects.filter(pk=user.pk).update(otp_expires_at=timezone.now())
        self.assertEqual(consume_challenge(user.pk, code, "2fa")[1], "otp_expired")
        self.assertEqual(issue_challenge(user.pk, "2fa")[0].otp_attempts, 0)

    def test_otp_single_use_purpose_and_ascii_boundaries(self):
        _, code, _ = issue_challenge(self.user.pk, "2fa")
        self.assertEqual(consume_challenge(self.user.pk, code, "registration")[1], "invalid_code")
        self.assertEqual(consume_challenge(self.user.pk, "１２３４５６", "2fa")[1], "invalid_code")
        self.assertEqual(consume_challenge(self.user.pk, code, "2fa")[1], "verified")
        self.assertEqual(consume_challenge(self.user.pk, code, "2fa")[1], "otp_expired")

    def test_database_throttle_shared_hashed_and_expiring(self):
        first, second = DatabaseRateLimiter(), DatabaseRateLimiter()
        self.assertTrue(first.consume("private-address@example.invalid", 1, 60)[0])
        self.assertFalse(second.consume("private-address@example.invalid", 1, 60)[0])
        row = AuthThrottleBucket.objects.get()
        self.assertNotIn("private", row.pk)
        self.assertEqual(len(row.pk), 64)
        AuthThrottleBucket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertTrue(second.consume("private-address@example.invalid", 1, 60)[0])

    def test_throttle_database_failure_fails_closed_without_exception_values(self):
        with patch.object(
            AuthThrottleBucket.objects,
            "get_or_create",
            side_effect=DatabaseError("secret-address@example.invalid"),
        ):
            with self.assertLogs("accounts.security", level="ERROR") as logs:
                self.assertFalse(DatabaseRateLimiter().consume("ip", 5, 60)[0])
        self.assertNotIn("secret-address", " ".join(logs.output))

    def test_password_recovery_and_change_forms_reject_weak_passwords(self):
        for password in ("password123", "123456789012"):
            forms = [
                ResetPasswordForm(
                    {"token": "token", "new_password": password, "confirm_password": password}
                ),
                ChangePasswordForm(
                    {
                        "current_password": "anything",
                        "new_password": password,
                        "confirm_password": password,
                    }
                ),
            ]
            for form in forms:
                with self.subTest(form=type(form).__name__, password=password):
                    self.assertFalse(form.is_valid())

    def test_password_change_rejects_account_similarity_and_preserves_password(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:change_password"),
            {
                "current_password": "RandomStrong3245!",
                "new_password": "security@example.invalid",
                "confirm_password": "security@example.invalid",
            },
        )
        self.assertIn("password_weak", response.url)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("RandomStrong3245!"))

    def test_missing_and_exact_expiry_sessions_are_revoked(self):
        for expiry in (None, timezone.now()):
            self.client.force_login(self.user)
            token = self.client.session["session_token"]
            UserSession.objects.filter(session_token=hash_value(token)).update(expires_at=expiry)
            response = self.client.get(reverse("accounts:profile"))
            self.assertEqual(response.status_code, 302)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_google_subject_is_database_unique_but_null_and_empty_are_allowed(self):
        User.objects.filter(pk=self.user.pk).update(google_sub="google-subject")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(email="duplicate@example.invalid", google_sub="google-subject")
        for number, value in enumerate((None, None, "", "")):
            User.objects.create_user(email=f"unbound{number}@example.invalid", google_sub=value)

    def oauth(self, info, *, token="valid-token"):
        session = self.client.session
        session["oauth_state"] = "valid-state"
        session.save()
        provider = Mock()
        provider.post.return_value = Mock(status_code=200, json=lambda: {"access_token": token})
        provider.get.return_value = Mock(status_code=200, json=lambda: info)
        with patch("accounts.views.httpx.Client") as client:
            client.return_value.__enter__.return_value = provider
            return self.client.get(
                reverse("accounts:google_callback"), {"state": "valid-state", "code": "mock-code"}
            )

    def test_google_does_not_bypass_two_factor_or_reset_attempts(self):
        User.objects.filter(pk=self.user.pk).update(two_factor_enabled=True)
        _, _, _ = issue_challenge(self.user.pk, "2fa")
        User.objects.filter(pk=self.user.pk).update(otp_attempts=5)
        response = self.oauth({"email": self.user.email, "email_verified": True, "sub": "safe-sub"})
        self.assertIn("max_attempts", response.url)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.user.refresh_from_db()
        self.assertEqual(self.user.otp_attempts, 5)

    def test_google_inactive_account_cannot_login(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        response = self.oauth(
            {"email": self.user.email, "email_verified": True, "sub": "inactive-sub"}
        )
        self.assertIn("oauth_failed", response.url)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_google_rejects_malformed_identity_fields_and_token(self):
        identity = {"email": self.user.email, "email_verified": True, "sub": "subject"}
        for changed in (
            {"sub": None},
            {"sub": "x" * 101},
            {"email": 123},
            {"picture": "javascript:alert(1)"},
            {"name": {}},
            {"email_verified": "true"},
        ):
            with self.subTest(changed=changed):
                self.assertEqual(self.oauth(identity | changed).status_code, 400)
                self.assertNotIn("_auth_user_id", self.client.session)
        self.assertIn("oauth_failed", self.oauth(identity, token=None).url)

    def test_candidate_staff_and_unverified_admin_are_denied_admin_site(self):
        self.user.is_staff = True
        self.user.user_permissions.set(Permission.objects.all())
        self.user.save()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/admin/").status_code, 403)

        self.user.role, self.user.is_verified = "admin", False
        self.user.save()
        self.assertEqual(self.client.get("/admin/").status_code, 403)

    def test_stock_admin_password_login_cannot_bypass_otp_or_throttle(self):
        administrator = User.objects.create_superuser(
            email="secure-admin@example.invalid",
            password="AdminRandom342!",
            two_factor_enabled=True,
        )
        response = self.client.post(
            "/admin/login/", {"username": administrator.email, "password": "AdminRandom342!"}
        )
        self.assertIn("/auth/login?", response.url)
        self.assertNotIn("_auth_user_id", self.client.session)
        with patch("accounts.views.send_otp_email") as sender:
            response = self.client.post(
                "/auth/login",
                {"email": administrator.email, "password": "AdminRandom342!", "next": "/admin/"},
            )
        self.assertIn("2fa_code_sent", response.url)
        self.assertNotIn("_auth_user_id", self.client.session)
        code = sender.call_args.args[1]
        self.assertEqual(self.client.post("/auth/verify-otp", {"otp": code}).url, "/admin/")
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/logout/").status_code, 405)
        self.assertEqual(self.client.post("/admin/logout/").url, "/?logged_out=1")
        self.assertFalse(UserSession.objects.filter(user=administrator, is_active=True).exists())

    def test_non_superuser_reviewer_cannot_grant_privileges_or_view_password_hash(self):
        self.user.role, self.user.is_staff = "admin", True
        self.user.save()
        self.user.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="accounts", content_type__model="user"
            )
        )
        self.client.force_login(self.user)
        url = reverse("admin:accounts_user_change", args=[self.user.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.user.password)
        self.assertEqual(
            self.client.post(url, {"is_superuser": "on", "role": "admin"}).status_code, 403
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_superuser)
        self.assertFalse(admin.site._registry[User].has_add_permission(Mock(user=self.user)))

    def test_auth_private_pages_never_cache_or_leak_reset_token_as_referrer(self):
        for url in ("/auth/login", "/auth/reset-password?token=private-token"):
            response = self.client.get(url)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.client.force_login(self.user)
        for url in (
            "/profiles/",
            "/settings/",
            "/settings/download-data",
            "/dashboard/",
            "/alerts/",
        ):
            self.assertIn("no-store", self.client.get(url)["Cache-Control"])


class AuthenticationConcurrencyTests(TransactionTestCase):
    def test_atomic_throttle_reserves_exactly_limit_across_connections(self):
        barrier = Barrier(6)

        def worker(_):
            close_old_connections()
            try:
                barrier.wait(timeout=20)
                return DatabaseRateLimiter().consume("concurrent-login", 3, 300)[0]
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(pool.map(worker, range(6))), 3)
        self.assertEqual(AuthThrottleBucket.objects.get().attempts, 3)

    def test_concurrent_otp_consumption_has_exactly_one_winner(self):
        user = User.objects.create_user(email="concurrent-otp@example.invalid")
        _, code, _ = issue_challenge(user.pk, "2fa")
        barrier = Barrier(2)

        def worker(_):
            close_old_connections()
            try:
                barrier.wait(timeout=20)
                return consume_challenge(user.pk, code, "2fa")[1]
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(worker, range(2))).count("verified"), 1)
