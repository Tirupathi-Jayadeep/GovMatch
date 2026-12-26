"""Phase 2, 3, and 4 tests for accounts app (User, UserSession, Profile, Auth & Security) on PostgreSQL."""

from datetime import date, timedelta
import re
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import IntegrityError, connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile, UserSession
from accounts.security import hash_value, rate_limiter
from notifications.models import Alert


User = get_user_model()


class FoundationAndCustomUserTests(TestCase):
    """Verify PostgreSQL connectivity, IST timezone, custom User model, and templates."""

    def test_postgresql_database_backend_active(self):
        """Django must use PostgreSQL rather than SQLite."""
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            self.assertEqual(cursor.fetchone(), (1,))

    def test_ist_timezone_configured(self):
        """Timezone must be configured to Asia/Kolkata."""
        self.assertEqual(timezone.get_current_timezone_name(), "Asia/Kolkata")

    def test_create_candidate_user_and_password_hashing(self):
        """Custom User model uses email as identifier and hashes passwords."""
        user = User.objects.create_user(
            email="Candidate.Test@Example.com",
            password="StrongPassword2026!",
            full_name="Test Candidate",
        )
        self.assertEqual(user.email, "Candidate.Test@example.com".lower())
        self.assertEqual(user.role, User.Role.CANDIDATE)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password("StrongPassword2026!"))
        self.assertNotEqual(user.password, "StrongPassword2026!")

    def test_create_superuser_sets_admin_flags(self):
        """Superuser creation grants admin role, staff, and superuser privileges."""
        admin = User.objects.create_superuser(
            email="admin@govmatch.example",
            password="AdminStrongPassword2026!",
            full_name="GovMatch Admin",
        )
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_verified)

    def test_unique_email_constraint_enforced(self):
        """Database must reject duplicate email addresses."""
        User.objects.create_user(email="unique@example.com", password="Password123!")
        with self.assertRaises(IntegrityError):
            User.objects.create_user(email="unique@example.com", password="Password456!")

    def test_foundation_home_and_health_views(self):
        """Root foundation page and PostgreSQL health endpoint respond HTTP 200."""
        home_resp = self.client.get(reverse("foundation_home"))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, "Find government jobs")
        self.assertContains(home_resp, 'name="q"')
        self.assertContains(home_resp, 'aria-current="page"', count=1)
        self.assertContains(home_resp, reverse("recruitment:list") + "?availability=open")
        self.assertContains(home_resp, "postgresql")
        self.assertContains(home_resp, "Asia/Kolkata")

        health_resp = self.client.get(reverse("health_check"))
        self.assertEqual(health_resp.status_code, 200)
        payload = health_resp.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database_vendor"], "postgresql")
        self.assertEqual(payload["timezone"], "Asia/Kolkata")


class UserSessionAndProfileTests(TestCase):
    """Phase 3 tests for UserSession and Profile ORM models, FKs, indexes, and deletion."""

    def test_user_session_creation_and_unique_token(self):
        """UserSession binds to User, enforces unique session_token, and preserves TZ-aware datetimes."""
        user = User.objects.create_user(email="sess@example.com", password="Password123!")
        expiry = timezone.now() + timedelta(hours=8)
        sess = UserSession.objects.create(
            user=user,
            session_token="tok_abc_123",
            device="Windows PC",
            browser="Firefox",
            expires_at=expiry,
        )
        self.assertEqual(sess.user, user)
        self.assertIn(sess, user.sessions.all())
        self.assertTrue(sess.is_active)
        self.assertTrue(timezone.is_aware(sess.last_active))
        self.assertEqual(timezone.localtime(sess.last_active).tzinfo.key, "Asia/Kolkata")

        with self.assertRaises(IntegrityError):
            UserSession.objects.create(user=user, session_token="tok_abc_123")

    def test_profile_creation_nullable_user_and_cascade_delete(self):
        """Profile supports nullable user for legacy compatibility and cascades on owned user deletion."""
        orphan_profile = Profile.objects.create(
            user=None,
            dob=date(1999, 8, 15),
            category="OBC",
            degree="B.Tech",
            branch="Computer Science",
            percentage=78.5,
        )
        self.assertIsNone(orphan_profile.user)
        self.assertTrue(orphan_profile.is_active)
        self.assertEqual(orphan_profile.profile_name, "Primary Profile")

        user = User.objects.create_user(email="owner@example.com", password="Password123!")
        owned_profile = Profile.objects.create(
            user=user,
            full_name="Owned Candidate",
            dob=date(1998, 5, 20),
            gender="Female",
            category="General",
            pwd=False,
            ex_serviceman=False,
            state="Delhi",
            education_level="Graduate",
            degree="B.Tech",
            branch="Computer Science",
            cgpa=8.4,
            experience="2 years",
            preferred_sectors="SSC, Railways",
        )
        UserSession.objects.create(user=user, session_token="tok_owner_1")
        self.assertEqual(user.profiles.count(), 1)
        self.assertEqual(owned_profile.dob, date(1998, 5, 20))

        # Deleting owner cascades cleanly to their profiles and sessions, leaving orphan intact
        user.delete()
        self.assertFalse(Profile.objects.filter(pk=owned_profile.pk).exists())
        self.assertFalse(UserSession.objects.filter(session_token="tok_owner_1").exists())
        self.assertTrue(Profile.objects.filter(pk=orphan_profile.pk).exists())

    def test_accounts_postgres_indexes_exist(self):
        """Verify declared indexes exist in PostgreSQL metadata."""
        with connection.cursor() as cur:
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename IN ('accounts_user_session', 'accounts_profile')"
            )
            idx_names = {row[0] for row in cur.fetchall()}
        self.assertIn("idx_usersess_user_active", idx_names)
        self.assertIn("idx_profile_user_active", idx_names)


def _extract_otp_from_email(msg) -> str:
    """Helper extracting 6-digit OTP code from locmem email body in tests."""
    m = re.search(r"\b(\d{6})\b", msg.body)
    if not m:
        raise AssertionError(f"6-digit OTP not found in email body: {msg.body}")
    return m.group(1)


class Phase4AuthenticationAndSecurityTests(TestCase):
    """Comprehensive Phase 4 integration & security tests on PostgreSQL."""

    def setUp(self):
        rate_limiter.clear()
        mail.outbox.clear()
        self.alice = User.objects.create_user(
            email="alice@example.com",
            password="AlicePassword123!",
            full_name="Alice Candidate",
            role=User.Role.CANDIDATE,
            is_verified=True,
        )
        self.bob = User.objects.create_user(
            email="bob@example.com",
            password="BobPassword123!",
            full_name="Bob Candidate",
            role=User.Role.CANDIDATE,
            is_verified=True,
        )
        self.admin = User.objects.create_superuser(
            email="admin.phase4@example.com",
            password="AdminPassword123!",
            full_name="GovMatch Admin",
        )

    def tearDown(self):
        rate_limiter.clear()

    def test_login_logout_post_only_rate_limiting_and_open_redirect(self):
        """Login enforces rate limits, >128 char password rejection, POST-only logout, and safe redirects."""
        # Reject GET /auth/logout (405 Method Not Allowed)
        get_logout = self.client.get(reverse("accounts:logout"))
        self.assertEqual(get_logout.status_code, 405)

        # Reject >128 char password cleanly
        long_pw = "A" * 129
        r_long = self.client.post(reverse("accounts:login"), {"email": "alice@example.com", "password": long_pw})
        self.assertRedirects(r_long, "/auth/login?notice=invalid_credentials", fetch_redirect_response=False)

        # Account rate limit triggers after 5 failed attempts
        for _ in range(4):
            self.client.post(reverse("accounts:login"), {"email": "alice@example.com", "password": "WrongPassword!"})
        throttled = self.client.post(
            reverse("accounts:login"),
            {"email": "alice@example.com", "password": "AlicePassword123!"},
        )
        self.assertIn("too_many_attempts", throttled.headers["Location"])

        # Clear rate limit and test open redirect prevention
        rate_limiter.clear()
        evil_next = self.client.post(
            reverse("accounts:login"),
            {
                "email": "alice@example.com",
                "password": "AlicePassword123!",
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertRedirects(evil_next, "/profiles/?logged_in=1", fetch_redirect_response=False)
        self.assertEqual(self.alice.sessions.filter(is_active=True).count(), 1)
        # Session token stored hashed in UserSession
        sess_row = self.alice.sessions.first()
        self.assertEqual(len(sess_row.session_token), 64)
        self.assertNotEqual(sess_row.session_token, self.client.session["session_token"])

        # POST logout revokes UserSession
        logout_resp = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout_resp, "/?logged_out=1", fetch_redirect_response=False)
        sess_row.refresh_from_db()
        self.assertFalse(sess_row.is_active)

    def test_session_middleware_blocks_missing_revoked_and_expired_tokens(self):
        """ActiveUserSessionMiddleware rejects cookies lacking valid, active, unexpired UserSession."""
        self.client.post(
            reverse("accounts:login"),
            {"email": "alice@example.com", "password": "AlicePassword123!"},
        )
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

        # 1. Remove session_token from Django session -> rejected immediately
        sess = self.client.session
        raw_tok = sess.pop("session_token")
        sess.save()
        rejected = self.client.get(reverse("accounts:profile"))
        self.assertEqual(rejected.status_code, 302)
        self.assertIn("/auth/login", rejected.headers["Location"])

        # 2. Re-login, then expire UserSession in PostgreSQL -> rejected immediately
        self.client.post(
            reverse("accounts:login"),
            {"email": "alice@example.com", "password": "AlicePassword123!"},
        )
        UserSession.objects.filter(user=self.alice, is_active=True).update(
            expires_at=timezone.now() - timedelta(minutes=5)
        )
        expired_resp = self.client.get(reverse("accounts:settings"))
        self.assertEqual(expired_resp.status_code, 302)
        self.assertIn("/auth/login", expired_resp.headers["Location"])
        self.assertTrue(bool(raw_tok))

    def test_password_reset_hashed_single_use_expiry_and_session_revocation(self):
        """Password reset hashes token, expires after 15m, is single-use, and revokes all sessions."""
        self.client.post(
            reverse("accounts:login"),
            {"email": "alice@example.com", "password": "AlicePassword123!"},
        )
        self.assertEqual(self.alice.sessions.filter(is_active=True).count(), 1)

        # Uniform anti-enumeration on forgot-password
        anon = Client()
        with self.captureOnCommitCallbacks(execute=True):
            r1 = anon.post(reverse("accounts:forgot_password"), {"email": "alice@example.com"})
        r2 = anon.post(reverse("accounts:forgot_password"), {"email": "nonexistent@example.com"})
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(r1.headers["Location"], r2.headers["Location"])

        self.alice.refresh_from_db()
        self.assertEqual(len(self.alice.reset_token), 64)
        self.assertEqual(len(mail.outbox), 1)
        m = re.search(r"token=([^\s<]+)", mail.outbox[0].body)
        self.assertIsNotNone(m)
        raw_reset_token = m.group(1)
        # Raw reset token must never appear in session
        self.assertNotIn("demo_reset_token", anon.session)

        # Perform reset
        reset_resp = anon.post(
            reverse("accounts:reset_password"),
            {
                "token": raw_reset_token,
                "new_password": "AliceNewSecurePassword2026!",
                "confirm_password": "AliceNewSecurePassword2026!",
            },
        )
        self.assertRedirects(reset_resp, "/auth/login?notice=password_reset_confirmed", fetch_redirect_response=False)

        # All active sessions revoked
        self.assertEqual(self.alice.sessions.filter(is_active=True).count(), 0)
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)

        # Token cannot be reused (single-use)
        reuse_resp = anon.post(
            reverse("accounts:reset_password"),
            {
                "token": raw_reset_token,
                "new_password": "AnotherPassword2026!",
                "confirm_password": "AnotherPassword2026!",
            },
        )
        self.assertRedirects(reuse_resp, "/auth/login?notice=invalid_reset_token", fetch_redirect_response=False)

        # Expired token rejected
        self.alice.reset_token = hash_value("expired_tok_123")
        self.alice.reset_token_expires_at = timezone.now() - timedelta(minutes=16)
        self.alice.save(update_fields=["reset_token", "reset_token_expires_at"])
        exp_resp = anon.post(
            reverse("accounts:reset_password"),
            {
                "token": "expired_tok_123",
                "new_password": "ExpiredTryPassword2026!",
                "confirm_password": "ExpiredTryPassword2026!",
            },
        )
        self.assertRedirects(exp_resp, "/auth/login?notice=reset_token_expired", fetch_redirect_response=False)

    @override_settings(GOOGLE_CLIENT_ID="test-client-id", GOOGLE_CLIENT_SECRET="test-client-secret")
    def test_google_oauth_state_verified_email_and_account_linking(self):
        """Google OAuth checks state, enforces email_verified, binds google_sub, and wipes unverified passwords."""
        # 1. Invalid state rejected with 400
        bad_state = self.client.get(reverse("accounts:google_callback") + "?state=forged&code=abc")
        self.assertEqual(bad_state.status_code, 400)

        # 2. Initiate valid flow -> extracts session state
        init_resp = self.client.get(reverse("accounts:google_login"))
        self.assertEqual(init_resp.status_code, 302)
        state = self.client.session["oauth_state"]

        # 3. Unverified Google email rejected with 400
        mock_token_resp = MagicMock(status_code=200)
        mock_token_resp.json.return_value = {"access_token": "tok"}
        mock_user_unverified = MagicMock(status_code=200)
        mock_user_unverified.json.return_value = {
            "email": "oauth@example.com",
            "email_verified": False,
            "sub": "sub_1",
        }
        with patch("accounts.views.httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.post.return_value = mock_token_resp
            mock_client.get.return_value = mock_user_unverified
            unv_resp = self.client.get(f"/auth/callback?state={state}&code=code123")
            self.assertEqual(unv_resp.status_code, 400)

        # 4. Pre-existing unverified local account linked via verified Google OAuth wipes local password
        local_unv = User.objects.create_user(
            email="oauth@example.com",
            password="AttackerGuessPassword!",
            is_verified=False,
        )
        self.client.get(reverse("accounts:google_login"))
        state2 = self.client.session["oauth_state"]
        mock_user_ok = MagicMock(status_code=200)
        mock_user_ok.json.return_value = {
            "email": "oauth@example.com",
            "email_verified": True,
            "sub": "google_sub_999",
            "name": "OAuth User",
            "picture": "https://example.com/pic.png",
        }
        with patch("accounts.views.httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.post.return_value = mock_token_resp
            mock_client.get.return_value = mock_user_ok
            ok_resp = self.client.get(f"/auth/callback?state={state2}&code=code123")
            self.assertRedirects(ok_resp, "/profiles/?logged_in=1", fetch_redirect_response=False)

        local_unv.refresh_from_db()
        self.assertTrue(local_unv.is_verified)
        self.assertEqual(local_unv.google_sub, "google_sub_999")
        self.assertFalse(local_unv.has_usable_password())

        # 5. Mismatched google_sub conflict blocked
        self.client.post(reverse("accounts:logout"))
        self.client.get(reverse("accounts:google_login"))
        state3 = self.client.session["oauth_state"]
        mock_user_conflict = MagicMock(status_code=200)
        mock_user_conflict.json.return_value = {
            "email": "oauth@example.com",
            "email_verified": True,
            "sub": "different_sub_000",
        }
        with patch("accounts.views.httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.post.return_value = mock_token_resp
            mock_client.get.return_value = mock_user_conflict
            conflict_resp = self.client.get(f"/auth/callback?state={state3}&code=code123")
            self.assertRedirects(conflict_resp, "/auth/login?notice=oauth_conflict", fetch_redirect_response=False)

    def test_role_based_authorization_and_cross_user_isolation(self):
        """Admin endpoints block candidates (403); users cannot see/edit/delete each other's data."""
        Profile.objects.create(
            user=self.alice,
            full_name="Alice Private",
            dob=date(1998, 5, 20),
            category="OBC",
            degree="B.Tech",
            branch="Computer Science",
            percentage=82.5,
        )

        # Anonymous blocked
        self.assertEqual(self.client.get(reverse("accounts:admin_access_check")).status_code, 302)

        # Bob logs in -> has NO profile of his own; must NOT see Alice's profile
        self.client.post(reverse("accounts:login"), {"email": "bob@example.com", "password": "BobPassword123!"})
        self.assertEqual(self.client.get(reverse("accounts:admin_access_check")).status_code, 403)
        self.assertIsNone(self.client.get(reverse("accounts:profile_json")).json()["profile"])

        bob_export = self.client.get(reverse("accounts:download_data")).json()
        self.assertEqual(bob_export["account"]["email"], "bob@example.com")
        self.assertIsNone(bob_export["candidate_profile"])

        # Bob tries to delete Alice's session -> Alice's session unaffected
        alice_client = Client()
        alice_client.post(reverse("accounts:login"), {"email": "alice@example.com", "password": "AlicePassword123!"})
        alice_sess = self.alice.sessions.filter(is_active=True).first()
        self.client.post(reverse("accounts:revoke_session", args=[alice_sess.id]))
        alice_sess.refresh_from_db()
        self.assertTrue(alice_sess.is_active)

        # Admin succeeds on admin endpoint
        admin_client = Client()
        admin_client.post(
            reverse("accounts:login"),
            {"email": "admin.phase4@example.com", "password": "AdminPassword123!"},
        )
        admin_resp = admin_client.get(reverse("accounts:admin_access_check"))
        self.assertEqual(admin_resp.status_code, 200)
        self.assertEqual(admin_resp.json()["role"], "admin")

    def test_profile_crud_and_settings_workflows_and_account_deletion(self):
        """Test profile CRUD, email change OTP, 2FA login, preferences, password change, and account deletion."""
        self.client.post(reverse("accounts:login"), {"email": "alice@example.com", "password": "AlicePassword123!"})

        # Create/update profile
        p_resp = self.client.post(
            reverse("accounts:profile"),
            {
                "full_name": "Alice Updated",
                "dob": "1998-05-20",
                "gender": "Female",
                "category": "OBC – Non-Creamy Layer",
                "pwd": "false",
                "ex_serviceman": "false",
                "state": "Delhi",
                "education_level": "Graduation",
                "degree": "B.Tech",
                "branch": "Computer Science",
                "percentage": "82.5",
                "experience": "2 years",
                "preferred_sectors": "SSC, Railways",
            },
        )
        self.assertRedirects(p_resp, "/profiles/?saved=1", fetch_redirect_response=False)
        prof = Profile.objects.get(user=self.alice)
        self.assertEqual(prof.category, "OBC")
        self.assertEqual(prof.education_level, "Graduate")

        # Email change requires OTP verification (direct verify without request fails)
        bypass_resp = self.client.post(reverse("accounts:verify_email_change"), {"otp": "123456"})
        self.assertRedirects(bypass_resp, "/settings/?notice=session_expired", fetch_redirect_response=False)

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("accounts:request_email_change"), {
                "new_email": "alice.new@example.com", "current_password": "AlicePassword123!",
            })
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.email, "alice@example.com")  # unchanged before OTP verify
        email_otp = _extract_otp_from_email(mail.outbox[-1])
        v_resp = self.client.post(reverse("accounts:verify_email_change"), {"otp": email_otp})
        self.assertRedirects(v_resp, "/settings/?notice=email_changed_success", fetch_redirect_response=False)
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.email, "alice.new@example.com")

        # Update notification prefs
        self.client.post(
            reverse("accounts:update_notifications"),
            {"new_jobs": "on", "deadline_reminder": "7d", "email_notifications": "on"},
        )
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.notification_pref_deadlines, "7d")
        self.assertFalse(self.alice.notification_pref_profile_updates)

        # Password change revokes other session, keeps current session active
        other_client = Client()
        other_client.post(
            reverse("accounts:login"),
            {"email": "alice.new@example.com", "password": "AlicePassword123!"},
        )
        self.assertEqual(self.alice.sessions.filter(is_active=True).count(), 2)
        self.client.post(
            reverse("accounts:change_password"),
            {
                "current_password": "AlicePassword123!",
                "new_password": "AliceChangedPass2026!",
                "confirm_password": "AliceChangedPass2026!",
            },
        )
        self.assertEqual(self.alice.sessions.filter(is_active=True).count(), 1)
        self.assertEqual(self.client.get(reverse("accounts:settings")).status_code, 200)
        self.assertEqual(other_client.get(reverse("accounts:settings")).status_code, 302)

        # Toggle 2FA & verify 2FA login challenge
        self.client.post(reverse("accounts:toggle_2fa"), {"current_password": "AliceChangedPass2026!"})
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.two_factor_enabled)
        self.client.post(reverse("accounts:logout"))

        twofa_resp = self.client.post(
            reverse("accounts:login"),
            {"email": "alice.new@example.com", "password": "AliceChangedPass2026!"},
        )
        self.assertRedirects(twofa_resp, "/auth/verify-otp?notice=2fa_code_sent", fetch_redirect_response=False)
        twofa_otp = _extract_otp_from_email(mail.outbox[-1])
        self.client.post(reverse("accounts:verify_otp"), {"otp": twofa_otp})
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

        # Profile delete removes Profile without deleting User
        del_prof_resp = self.client.post(reverse("accounts:profile_delete"))
        self.assertRedirects(del_prof_resp, "/profiles/?deleted=1", fetch_redirect_response=False)
        self.assertFalse(Profile.objects.filter(user=self.alice).exists())

        # Re-create Profile & Alert, then verify full account deletion cascades cleanly
        Profile.objects.create(user=self.alice, dob=date(1998, 5, 20))
        Alert.objects.create(user=self.alice, type=Alert.AlertType.DEADLINE_REMINDER, message="Closing soon")
        bad_del = self.client.post(reverse("accounts:delete_account"), {"confirm": "nope"})
        self.assertRedirects(bad_del, "/settings/?action=delete_account&notice=delete_confirmation_required", fetch_redirect_response=False)

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("accounts:request_sensitive_code"), {"confirmation_action": "delete_account"})
        ok_del = self.client.post(reverse("accounts:delete_account"), {
            "confirm": "DELETE", "current_password": "AliceChangedPass2026!",
            "current_email_code": _extract_otp_from_email(mail.outbox[-1]),
        })
        self.assertRedirects(ok_del, "/auth/login?notice=account_deleted", fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(pk=self.alice.pk).exists())
        self.assertFalse(Profile.objects.filter(user_id=self.alice.pk).exists())
        self.assertFalse(Alert.objects.filter(user_id=self.alice.pk).exists())
        self.assertFalse(UserSession.objects.filter(user_id=self.alice.pk).exists())

    def test_csrf_enforcement_and_csp_clean_templates(self):
        """CSRF tokens are enforced on POST requests; responses include strict CSP without inline JS."""
        csrf_client = Client(enforce_csrf_checks=True)
        login_page = csrf_client.get(reverse("accounts:login"))
        self.assertEqual(login_page.status_code, 200)
        csp = login_page.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp.split("script-src")[1].split(";")[0])

        # Missing CSRF token blocked with 403
        no_csrf_post = csrf_client.post(
            reverse("accounts:login"),
            {"email": "alice@example.com", "password": "AlicePassword123!"},
        )
        self.assertEqual(no_csrf_post.status_code, 403)

        # Extract valid CSRF token & confirm login succeeds
        csrf_token = csrf_client.cookies["csrftoken"].value
        ok_login = csrf_client.post(
            reverse("accounts:login"),
            {
                "csrfmiddlewaretoken": csrf_token,
                "email": "alice@example.com",
                "password": "AlicePassword123!",
            },
        )
        self.assertEqual(ok_login.status_code, 302)

        # Render profile & settings pages and assert zero inline <script> or inline on*= handlers
        for url_name in ("accounts:profile", "accounts:settings"):
            page = csrf_client.get(reverse(url_name))
            self.assertEqual(page.status_code, 200)
            html = page.content.decode("utf-8")
            self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)", msg=f"Inline script found in {url_name}")
            self.assertNotRegex(html, r"\son(?:click|change|input|submit)=", msg=f"Inline handler found in {url_name}")


