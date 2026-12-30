"""Phase 8 PostgreSQL tracking, dashboard, reminder, outbox and isolation contracts."""

from datetime import date, datetime, timedelta, timezone as utc_timezone
from io import StringIO
from itertools import count as counter
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import json
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.contrib.auth.models import Permission
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.http import Http404
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile, User
from eligibility.models import EligibilityResult
from eligibility.services import evaluate_for_user, evaluation_date
from eligibility.tracking import track_post, update_tracking
from notifications.models import Alert
from notifications.services import (
    deliver_pending_alerts,
    emit_alert,
    process_recruitment_alerts,
    process_reminders,
)
from recruitment.models import Notification, Post, Source
from recruitment.review import publish_notification


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class Phase8Fixtures(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = evaluation_date()
        cls.user = User.objects.create_user(email="phase8-owner@example.invalid", password=None)
        cls.other = User.objects.create_user(email="phase8-other@example.invalid", password=None)
        cls.profile = Profile.objects.create(
            user=cls.user,
            dob=date(2000, 1, 1),
            category="General",
            degree="B.Tech",
            full_name="Candidate One",
            profile_name="Primary",
        )
        cls.other_profile = Profile.objects.create(
            user=cls.other, dob=date(2000, 1, 1), category="General", degree="Master"
        )
        cls.source = Source.objects.create(name="SSC", base_url="https://ssc.gov.in")
        cls.notice = Notification.objects.create(
            review_state="approved",
            source=cls.source,
            title="SSC Recruitment",
            url="https://ssc.gov.in/phase8.pdf",
            apply_url="https://ssc.gov.in/apply",
            age_cutoff_date=cls.today,
            last_date=cls.today + timedelta(days=3),
            raw_text="Age: 18 to 30.",
        )
        cls.post = Post.objects.create(
            notification=cls.notice,
            post_name="Technical Engineer",
            age_min=18,
            age_max=30,
            required_degree="Bachelor",
            confidence="high",
            source_clause="18 to 30.",
            source_page=1,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def tracked(self, status="saved", user=None, profile=None):
        return track_post(user or self.user, (profile or self.profile).pk, self.post.pk, status)

    def alert(self, user=None, **extra):
        return Alert.objects.create(
            user=user or self.user,
            type="new_eligible",
            notification=self.notice,
            post=self.post,
            message="Private candidate alert",
            **extra,
        )

    def route(self, name, *args):
        return reverse(name, args=args)


class ApplicationTests(Phase8Fixtures):
    def test_publication_day_controls_discovery_tracking_and_worker_in_ist(self):
        from zoneinfo import ZoneInfo

        tomorrow = self.today + timedelta(days=1)
        release = datetime.combine(tomorrow, datetime.min.time(), ZoneInfo("Asia/Kolkata"))
        self.notice.published_on = tomorrow
        self.notice.save()
        links = [
            self.route("recruitment:detail", self.notice.pk),
            self.route("recruitment:post", self.post.pk),
            self.route("eligibility:evaluate", self.post.pk),
            self.route("eligibility:track_post", self.post.pk),
        ]
        with patch("django.utils.timezone.now", return_value=release - timedelta(seconds=1)):
            # Midnight may be more than one session lifetime from the test run.
            self.client.force_login(self.user)
            self.assertFalse(self.notice.application_link)
            with self.assertRaisesMessage(ValidationError, "publication date"):
                publish_notification(self.notice.pk)
            for url in links:
                self.assertEqual(self.client.get(url).status_code, 404, url)
            for name in ("recruitment:list", "recruitment:json", "eligibility:discover"):
                self.assertNotContains(self.client.get(self.route(name)), self.notice.title)
            with self.assertRaises(Http404):
                self.tracked()
            self.assertEqual(process_recruitment_alerts()["created"], 0)
            self.assertFalse(EligibilityResult.objects.exists())
            self.assertFalse(Alert.objects.exists())
        with patch("django.utils.timezone.now", return_value=release):
            self.assertEqual(self.notice.application_link, self.notice.apply_url)
            for url in links:
                self.assertEqual(self.client.get(url).status_code, 200, url)
            self.assertContains(self.client.get(self.route("eligibility:discover")), self.post.post_name)
            self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["created"], 1)

    def test_deferred_notice_stops_reminders_and_outbox(self):
        self.tracked()
        self.assertEqual(process_reminders()["created"], 1)
        Notification.objects.filter(pk=self.notice.pk).update(published_on=self.today + timedelta(days=1))
        self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
        self.assertEqual(process_reminders()["created"], 0)
        self.assertFalse(mail.outbox)

    def test_invalid_service_creation_rolls_back_evaluation_and_tracking_together(self):
        with self.assertRaises(ValidationError):
            track_post(self.user, self.profile.pk, self.post.pk, "unsupported")
        self.assertEqual(EligibilityResult.objects.count(), 0)

    def test_scoped_recheck_validates_notification_and_does_not_touch_other_users(self):
        private = Notification.objects.create(
            title="Private", url="https://ssc.gov.in/private", review_state="pending"
        )
        for value in ("invalid", private.pk, 999999):
            response = self.client.post(
                self.route("eligibility:recheck"),
                {"profile": self.profile.pk, "notification_id": value},
            )
            self.assertEqual(response.status_code, 400)
        response = self.client.post(
            self.route("eligibility:recheck"),
            {"profile": self.profile.pk, "notification_id": self.notice.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(EligibilityResult.objects.filter(profile=self.profile).count(), 1)
        self.assertFalse(EligibilityResult.objects.filter(profile=self.other_profile).exists())

    def test_applied_creation_preserves_unique_pair_first_date_and_evidence(self):
        first = track_post(
            self.user,
            self.profile.pk,
            self.post.pk,
            "applied",
            application_ref="REG-1",
            application_notes="Submitted",
        )
        self.assertEqual(first.verdict, "eligible")
        self.assertTrue(timezone.is_aware(first.applied_on))
        again = track_post(
            self.user, self.profile.pk, self.post.pk, "applied", application_ref="REG-2"
        )
        self.assertEqual(first.pk, again.pk)
        self.assertEqual(first.applied_on, again.applied_on)
        self.assertEqual(again.application_ref, "REG-2")
        self.assertEqual(again.application_notes, "Submitted")
        self.assertEqual(EligibilityResult.objects.count(), 1)

    def test_all_supported_transitions_keep_original_application_history(self):
        result = track_post(
            self.user, self.profile.pk, self.post.pk, "applied", application_ref="Original"
        )
        for status in ("saved", "ignored", "pending", "applied"):
            current = update_tracking(self.user, result.pk, status)
            self.assertEqual(current.result_status, status)
            self.assertEqual(current.applied_on, result.applied_on)
            self.assertEqual(current.application_ref, "Original")

    def test_saved_creation_removal_and_repeated_save(self):
        first, again = self.tracked(), self.tracked()
        self.assertEqual(first.pk, again.pk)
        self.assertIsNone(again.applied_on)
        update_tracking(self.user, first.pk, "pending")
        self.assertEqual(EligibilityResult.objects.filter(result_status="saved").count(), 0)
        self.assertTrue(EligibilityResult.objects.filter(pk=first.pk).exists())

    def test_application_information_can_be_corrected_and_explicitly_cleared(self):
        result = self.tracked("applied")
        url = self.route("eligibility:tracking", result.pk)
        response = self.client.post(
            url,
            {
                "status": "applied",
                "application_ref": " R-9 ",
                "application_notes": " <script>unsafe()</script> ",
            },
        )
        self.assertEqual(response.status_code, 302)
        result.refresh_from_db()
        self.assertEqual(result.application_ref, "R-9")
        self.assertContains(self.client.get(url), "&lt;script&gt;")
        self.client.post(url, {"status": "applied", "application_ref": "", "application_notes": ""})
        result.refresh_from_db()
        self.assertIsNone(result.application_ref)
        self.assertIsNone(result.application_notes)

    def test_invalid_status_identifiers_and_lengths_do_not_modify_records(self):
        result = self.tracked()
        for values in (
            {"status": "cancelled"},
            {"status": "applied", "application_ref": "x" * 101},
            {"status": "applied", "application_notes": "x" * 5001},
        ):
            self.assertEqual(
                self.client.post(self.route("eligibility:tracking", result.pk), values).status_code,
                400,
            )
        with self.assertRaises(ValidationError):
            update_tracking(self.user, result.pk, "unsupported")
        result.refresh_from_db()
        self.assertEqual(result.result_status, "saved")
        with self.assertRaises(IntegrityError), transaction.atomic():
            EligibilityResult.objects.filter(pk=result.pk).update(result_status="unsupported")

    def test_foreign_profile_record_orphan_and_admin_do_not_bypass_ownership(self):
        other = self.tracked(user=self.other, profile=self.other_profile)
        for method in (self.client.get, self.client.post):
            self.assertEqual(
                method(
                    self.route("eligibility:tracking", other.pk), {"status": "applied"}
                ).status_code,
                404,
            )
        response = self.client.post(
            self.route("eligibility:track_post", self.post.pk),
            {"profile": self.other_profile.pk, "status": "saved"},
        )
        self.assertEqual(response.status_code, 400)
        orphan = Profile.objects.create(user=None, dob=date(2000, 1, 1))
        with self.assertRaises(Http404):
            track_post(self.user, orphan.pk, self.post.pk, "saved")
        self.user.role, self.user.is_staff = "admin", True
        self.user.save(update_fields=["role", "is_staff"])
        with self.assertRaises(Http404):
            update_tracking(self.user, other.pk, "applied")

    def test_authentication_csrf_and_gets_do_not_create_tracking(self):
        self.assertEqual(
            self.client.get(self.route("eligibility:track_post", self.post.pk)).status_code, 200
        )
        self.assertEqual(EligibilityResult.objects.count(), 0)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(
            csrf.post(
                self.route("eligibility:track_post", self.post.pk),
                {"profile": self.profile.pk, "status": "saved"},
            ).status_code,
            403,
        )
        csrf.get(self.route("eligibility:track_post", self.post.pk))
        token = csrf.cookies["csrftoken"].value
        self.assertEqual(
            csrf.post(
                self.route("eligibility:track_post", self.post.pk),
                {"profile": self.profile.pk, "status": "saved", "csrfmiddlewaretoken": token},
            ).status_code,
            302,
        )
        self.client.logout()
        self.assertEqual(self.client.get(self.route("eligibility:dashboard")).status_code, 302)
        for attribute in ("is_active", "is_verified"):
            setattr(self.user, attribute, False)
            with self.assertRaises(PermissionDenied):
                update_tracking(self.user, EligibilityResult.objects.get().pk, "saved")
            setattr(self.user, attribute, True)

    def test_closed_expired_historical_tracking_is_editable_without_application_links(self):
        result = self.tracked("applied")
        for change in (
            {"status": "cancelled"},
            {"last_date": self.today - timedelta(days=1)},
            {"is_current": False},
        ):
            Notification.objects.filter(pk=self.notice.pk).update(**change)
            update_tracking(self.user, result.pk, "pending")
            response = self.client.get(self.route("eligibility:tracking", result.pk))
            self.assertContains(response, "original application date")
            self.assertNotContains(response, "https://ssc.gov.in/apply")
        self.assertEqual(
            self.client.get(self.route("eligibility:track_post", self.post.pk)).status_code, 404
        )

    def test_post_tracking_form_creates_saved_or_applied_record_and_recheck_preserves_it(self):
        response = self.client.post(
            self.route("eligibility:track_post", self.post.pk),
            {"profile": self.profile.pk, "status": "applied", "application_ref": "KEEP"},
        )
        self.assertEqual(response.status_code, 302)
        original = EligibilityResult.objects.get()
        self.assertEqual(self.client.get(self.route("eligibility:recheck")).status_code, 405)
        response = self.client.post(self.route("eligibility:recheck"), {"profile": self.profile.pk})
        self.assertEqual(response.status_code, 302)
        original.refresh_from_db()
        self.assertEqual(original.application_ref, "KEEP")
        self.assertEqual(original.result_status, "applied")


class DashboardTests(Phase8Fixtures):
    def populate(self, count=3):
        rows = []
        for index in range(count):
            post = Post.objects.create(
                notification=self.notice,
                post_name=f"Officer {index:02}",
                required_degree="Bachelor",
                confidence="high",
            )
            rows.append(
                EligibilityResult.objects.create(
                    profile=self.profile,
                    post=post,
                    verdict=("eligible", "not_eligible", "check")[index % 3],
                    result_status=("saved", "applied", "pending")[index % 3],
                )
            )
        return rows

    def test_statistics_profile_summary_recent_results_deadlines_and_alerts_are_owned(self):
        self.populate()
        self.tracked(user=self.other, profile=self.other_profile)
        self.alert()
        self.alert(user=self.other)
        response = self.client.get(self.route("eligibility:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["counts"],
            {
                "total": 3,
                "eligible": 1,
                "not_eligible": 1,
                "check": 1,
                "saved": 1,
                "applied": 1,
                "closing_soon": 3,
            },
        )
        self.assertEqual(len(response.context["page_obj"]), 1)
        self.assertEqual(response.context["unread_count"], 1)
        self.assertContains(response, "Candidate One")
        self.assertEqual(len(response.context["recent_results"]), 3)

    def test_search_source_verdict_status_sort_group_and_display_filters(self):
        self.populate(5)
        base = {"verdict_filter": "all"}
        for extra, count in (
            ({"search": "Officer 03"}, 1),
            ({"source_filter": self.source.pk}, 5),
            ({"verdict_filter": "not_eligible"}, 2),
            ({"status_filter": "saved"}, 2),
            ({"education_filter": "ug"}, 5),
            ({"sector_filter": "Staff Selection (SSC)"}, 5),
            ({"job_type_filter": "Officer / Executive"}, 5),
            ({"location_filter": "All India"}, 5),
            ({"deadline_filter": "closing_soon"}, 5),
            ({"deadline_filter": "expired"}, 0),
        ):
            with self.subTest(extra=extra):
                response = self.client.get(self.route("eligibility:dashboard"), base | extra)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["page_obj"].paginator.count, count)
        response = self.client.get(
            self.route("eligibility:dashboard"),
            base | {"sort_by": "post_name", "group_by": "sector"},
        )
        self.assertEqual(response.context["page_obj"][0].post.post_name, "Officer 00")
        self.assertEqual(response.context["grouped"][0][0], "Staff Selection (SSC)")

    def test_saved_applied_and_profile_selection_never_mix_candidates(self):
        self.populate(5)
        second = Profile.objects.create(
            user=self.user, dob=date(2000, 1, 1), is_active=False, profile_name="Second"
        )
        EligibilityResult.objects.create(
            profile=second, post=self.post, verdict="check", result_status="applied"
        )
        for route, count in (("saved", 2), ("applied", 2)):
            response = self.client.get(self.route("eligibility:" + route))
            self.assertEqual(response.context["page_obj"].paginator.count, count)
        response = self.client.get(self.route("eligibility:applied"), {"profile": second.pk})
        self.assertEqual(response.context["page_obj"].paginator.count, 1)
        self.assertEqual(response.context["profile"].pk, second.pk)
        self.assertEqual(
            self.client.get(
                self.route("eligibility:dashboard"), {"profile": self.other_profile.pk}
            ).status_code,
            400,
        )

    def test_pagination_empty_invalid_deleted_source_and_expired_views(self):
        self.assertContains(
            self.client.get(self.route("eligibility:dashboard")), "No matching records"
        )
        self.populate(25)
        response = self.client.get(
            self.route("eligibility:dashboard"), {"verdict_filter": "all", "page": "2"}
        )
        self.assertEqual(len(response.context["page_obj"]), 5)
        self.assertContains(response, "verdict_filter=all")
        self.assertEqual(
            self.client.get(self.route("eligibility:dashboard"), {"sort_by": "unsafe"}).status_code,
            400,
        )
        self.source.delete()
        response = self.client.get(self.route("eligibility:dashboard"), {"verdict_filter": "all"})
        self.assertContains(response, "Official source unavailable")
        Notification.objects.filter(pk=self.notice.pk).update(status="cancelled")
        response = self.client.get(
            self.route("eligibility:dashboard"),
            {"deadline_filter": "closed", "verdict_filter": "all"},
        )
        self.assertEqual(response.context["page_obj"].paginator.count, 25)
        self.assertNotContains(response, "Official application</a>")

    def test_dashboard_reads_do_not_evaluate_or_create_and_queries_do_not_grow_per_row(self):
        self.populate(1)
        with patch("eligibility.dashboard.evaluate_for_user") as evaluate:
            with CaptureQueriesContext(connection) as small:
                self.client.get(self.route("eligibility:dashboard"), {"verdict_filter": "all"})
            evaluate.assert_not_called()
        before = EligibilityResult.objects.count()
        self.populate(24)
        with CaptureQueriesContext(connection) as large:
            response = self.client.get(
                self.route("eligibility:dashboard"), {"verdict_filter": "all"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(large), len(small) + 1)
        self.assertLessEqual(len(large), 20)
        self.assertEqual(EligibilityResult.objects.count(), before + 24)


class AlertViewTests(Phase8Fixtures):
    def test_read_unread_dismiss_history_and_all_actions_are_owned(self):
        own, other = self.alert(), self.alert(user=self.other)
        for action in ("read", "unread", "dismiss"):
            self.assertEqual(
                self.client.get(self.route("notifications:action", own.pk, action)).status_code, 405
            )
            self.assertEqual(
                self.client.post(self.route("notifications:action", other.pk, action)).status_code,
                404,
            )
            self.assertEqual(
                self.client.post(self.route("notifications:action", own.pk, action)).status_code,
                302,
            )
            own.refresh_from_db()
            if action == "read":
                self.assertIsNotNone(own.read_at)
            if action == "unread":
                self.assertIsNone(own.read_at)
        self.assertTrue(own.dismissed)
        self.assertEqual(
            self.client.get(self.route("notifications:list")).context["page_obj"].paginator.count, 0
        )
        self.assertEqual(
            self.client.get(self.route("notifications:list"), {"show_all": "1"})
            .context["page_obj"]
            .paginator.count,
            1,
        )
        self.client.post(self.route("notifications:all", "read"))
        other.refresh_from_db()
        self.assertIsNone(other.read_at)
        another = self.alert()
        self.client.post(self.route("notifications:all", "dismiss"))
        another.refresh_from_db()
        self.assertTrue(another.dismissed)
        other.refresh_from_db()
        self.assertFalse(other.dismissed)

    def test_alert_filters_pagination_empty_states_and_query_efficiency(self):
        self.assertContains(self.client.get(self.route("notifications:list")), "No alerts match")
        Alert.objects.bulk_create(
            [
                Alert(
                    user=self.user,
                    type="new_eligible",
                    message=f"Record {i}",
                    notification=self.notice,
                )
                for i in range(24)
            ]
        )
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(
                self.route("notifications:list"), {"read": "unread", "page": 2}
            )
        self.assertEqual(len(response.context["page_obj"]), 4)
        self.assertLessEqual(len(queries), 8)
        self.assertEqual(
            self.client.get(self.route("notifications:list"), {"type": "invalid"}).status_code, 400
        )

    def test_alert_actions_require_auth_csrf_and_unknown_actions_are_rejected(self):
        alert = self.alert()
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(
            csrf.post(self.route("notifications:action", alert.pk, "read")).status_code, 403
        )
        self.assertEqual(csrf.post(self.route("notifications:all", "read")).status_code, 403)
        self.assertEqual(
            self.client.post(self.route("notifications:action", alert.pk, "delete")).status_code,
            400,
        )
        self.client.logout()
        self.assertEqual(self.client.get(self.route("notifications:list")).status_code, 302)


class ReminderTests(Phase8Fixtures):
    def test_saved_and_applied_reminders_are_owned_and_idempotent(self):
        self.tracked()
        self.tracked("applied", user=self.other, profile=self.other_profile)
        self.assertEqual(process_reminders()["created"], 2)
        self.assertEqual(process_reminders()["created"], 0)
        self.assertEqual(
            set(Alert.objects.values_list("user_id", flat=True)), {self.user.pk, self.other.pk}
        )
        self.assertFalse(Alert.objects.filter(user__isnull=True).exists())

    def test_preferences_windows_off_and_catchup_today(self):
        self.tracked()
        for preference, days, expected in (
            ("1d", 3, 0),
            ("off", 0, 0),
            ("7d", 8, 0),
            ("3d", 3, 1),
            ("1d", 1, 1),
            ("1d", 0, 1),
        ):
            with self.subTest(preference=preference, days=days):
                Alert.objects.all().delete()
                User.objects.filter(pk=self.user.pk).update(notification_pref_deadlines=preference)
                Notification.objects.filter(pk=self.notice.pk).update(
                    last_date=self.today + timedelta(days=days)
                )
                self.assertEqual(process_reminders()["created"], expected)

    def test_missing_expired_closed_pending_superseded_and_pending_status_are_excluded(self):
        result = self.tracked()
        for values in (
            {"last_date": None},
            {"last_date": self.today - timedelta(days=1)},
            {"status": "cancelled"},
            {"status": "error"},
            {"review_state": "pending"},
            {"is_current": False},
        ):
            with self.subTest(values=values):
                Notification.objects.filter(pk=self.notice.pk).update(
                    last_date=self.today, status="new", review_state="approved", is_current=True
                )
                Notification.objects.filter(pk=self.notice.pk).update(**values)
                self.assertEqual(process_reminders()["created"], 0)
        Notification.objects.filter(pk=self.notice.pk).update(
            last_date=self.today, status="new", review_state="approved", is_current=True
        )
        update_tracking(self.user, result.pk, "pending")
        self.assertEqual(process_reminders()["created"], 0)

    def test_deadline_change_creates_one_new_event_but_same_date_or_profile_does_not(self):
        self.tracked()
        duplicate = Profile.objects.create(user=self.user, dob=date(2000, 1, 1), degree="Bachelor")
        EligibilityResult.objects.create(
            profile=duplicate, post=self.post, verdict="check", result_status="saved"
        )
        self.assertEqual(process_reminders()["created"], 1)
        Notification.objects.filter(pk=self.notice.pk).update(
            last_date=self.today + timedelta(days=2)
        )
        self.assertEqual(process_reminders()["created"], 1)
        self.assertEqual(process_reminders()["created"], 0)
        self.assertEqual(Alert.objects.count(), 2)

    def test_ist_date_boundary_ignores_host_or_active_timezone(self):
        self.tracked()
        Notification.objects.filter(pk=self.notice.pk).update(last_date=date(2026, 7, 2))
        User.objects.filter(pk=self.user.pk).update(notification_pref_deadlines="1d")
        with (
            timezone.override("America/Los_Angeles"),
            patch(
                "django.utils.timezone.now",
                return_value=datetime(2026, 7, 1, 20, 0, tzinfo=utc_timezone.utc),
            ),
        ):
            self.assertEqual(evaluation_date(), date(2026, 7, 2))
            self.assertEqual(process_reminders()["created"], 1)

    def test_inactive_unverified_or_orphan_profiles_do_not_get_reminders(self):
        self.tracked()
        for field in ("is_active", "is_verified"):
            User.objects.filter(pk=self.user.pk).update(**{field: False})
            self.assertEqual(process_reminders()["created"], 0)
            User.objects.filter(pk=self.user.pk).update(**{field: True})
        Profile.objects.filter(pk=self.profile.pk).update(user=None)
        self.assertEqual(process_reminders()["created"], 0)

    def test_command_outputs_json_and_does_not_deliver_without_explicit_option(self):
        self.tracked()
        output = StringIO()
        with patch("accounts.email.send_alert_email") as send:
            call_command("process_reminders", stdout=output)
            send.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())["created"], 1)
        output = StringIO()
        call_command("process_reminders", stdout=output)
        self.assertEqual(json.loads(output.getvalue())["created"], 0)


class RecruitmentAlertTests(Phase8Fixtures):
    def test_manual_recheck_cannot_hide_first_deadline_change(self):
        self.tracked("applied")
        deadline = self.today + timedelta(days=19)
        Notification.objects.filter(pk=self.notice.pk).update(last_date=deadline)
        evaluate_for_user(self.user, self.profile.pk, self.post.pk)
        self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["created"], 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.type, "corrigendum")
        self.assertIn(f"{deadline:%d %b %Y}", alert.message)
        self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["created"], 0)

    def test_cancellation_before_first_sweep_reaches_applicant_once(self):
        original = self.tracked("applied")
        Notification.objects.filter(pk=self.notice.pk).update(status="cancelled")
        self.assertEqual(process_recruitment_alerts()["created"], 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.user_id, self.user.pk)
        self.assertEqual(alert.type, "corrigendum")
        self.assertIn("cancelled", alert.message)
        self.assertNotIn("deadline", alert.message)
        self.assertEqual(process_recruitment_alerts()["created"], 0)
        self.assertEqual(process_reminders()["created"], 0)
        original.refresh_from_db()
        self.assertEqual(original.result_status, "applied")

    def test_first_sweep_detects_shortened_deadline_even_after_close(self):
        self.tracked()
        deadline = self.today - timedelta(days=1)
        Notification.objects.filter(pk=self.notice.pk).update(
            last_date=deadline, title="A" * 500
        )
        self.assertEqual(process_recruitment_alerts()["created"], 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.type, "corrigendum")
        self.assertIn(f"{deadline:%d %b %Y}", alert.message)
        self.assertEqual(process_recruitment_alerts()["created"], 0)

    def test_missing_deadline_update_does_not_reuse_previous_date(self):
        self.tracked()
        Notification.objects.filter(pk=self.notice.pk).update(last_date=None)
        process_recruitment_alerts(user_id=self.user.pk)
        alert = Alert.objects.get()
        self.assertEqual(alert.type, "corrigendum")
        self.assertIn("Deadline unconfirmed", alert.message)
        self.assertNotIn(f"{self.notice.last_date:%d %b %Y}", alert.message)

    def test_bounded_match_work_can_resume_at_next_pair(self):
        first = process_recruitment_alerts(pair_limit=1)
        self.assertEqual(first["pairs_processed"], 1)
        self.assertEqual(Alert.objects.count(), 1)
        second = process_recruitment_alerts(pair_limit=1, after=first["resume_after"])
        self.assertEqual(second["pairs_processed"], 1)
        final = process_recruitment_alerts(pair_limit=1, after=second["resume_after"])
        self.assertIsNone(final["resume_after"])
        self.assertEqual(Alert.objects.count(), 2)

    def test_official_application_portal_change_is_a_tracked_update(self):
        process_recruitment_alerts(user_id=self.user.pk)
        Notification.objects.filter(pk=self.notice.pk).update(
            apply_url="https://ssc.gov.in/new-portal"
        )
        self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["created"], 1)
        self.assertEqual(Alert.objects.filter(user=self.user, type="corrigendum").count(), 1)
        self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["created"], 0)

    def test_profile_selection_flags_do_not_discard_matches_or_duplicate_user_alerts(self):
        self.profile.is_active = False
        self.profile.save(update_fields=["is_active"])
        Profile.objects.create(
            user=self.user, dob=date(2000, 1, 1), degree="Bachelor", category="General"
        )
        stats = process_recruitment_alerts(user_id=self.user.pk)
        self.assertEqual(stats["evaluated"], 2)
        self.assertEqual(stats["created"], 1)
        self.assertEqual(Alert.objects.filter(user=self.user).count(), 1)

    def test_failed_alert_generation_rolls_back_the_candidate_pair(self):
        with patch(
            "notifications.services.emit_alert", side_effect=RuntimeError("simulated failure")
        ):
            self.assertEqual(process_recruitment_alerts(user_id=self.user.pk)["errors"], 1)
        self.assertFalse(EligibilityResult.objects.filter(profile=self.profile).exists())
        self.assertEqual(Alert.objects.count(), 0)

    def test_scoped_commands_do_not_process_other_candidates_and_invalid_ids_fail(self):
        output = StringIO()
        call_command("process_alerts", user_id=self.user.pk, stdout=output)
        self.assertEqual(json.loads(output.getvalue())["created"], 1)
        self.assertFalse(Alert.objects.filter(user=self.other).exists())
        self.assertFalse(EligibilityResult.objects.filter(profile=self.other_profile).exists())
        for command in ("process_alerts", "process_reminders"):
            with self.assertRaises(CommandError):
                call_command(command, user_id=-1, stdout=StringIO())

    def test_owner_guard_refuses_unassigned_historical_rows_without_reassignment(self):
        migration = import_module("notifications.migrations.0002_owned_alert_delivery")
        manager = Mock()
        manager.objects.using.return_value.filter.return_value.exists.return_value = True
        apps = Mock()
        apps.get_model.return_value = manager
        with self.assertRaisesMessage(RuntimeError, "explicit ownership review"):
            migration.require_owned_alerts(
                apps, SimpleNamespace(connection=SimpleNamespace(alias="default"))
            )
        manager.objects.update.assert_not_called()
        manager.objects.delete.assert_not_called()

    def test_admin_monitoring_requires_permission_and_cannot_reassign_or_create_alerts(self):
        alert = self.alert(user=self.other)
        self.user.role, self.user.is_staff = "admin", True
        self.user.save(update_fields=["role", "is_staff"])
        url = reverse("admin:notifications_alert_changelist")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.user.user_permissions.add(
            Permission.objects.get(codename="view_alert", content_type__app_label="notifications")
        )
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(
            self.client.post(
                reverse("admin:notifications_alert_change", args=[alert.pk]), {"user": self.user.pk}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse("admin:notifications_alert_add")).status_code, 403)

    def test_match_processing_generates_both_candidates_and_repeats_safely(self):
        first = process_recruitment_alerts()
        self.assertEqual(first["evaluated"], 2)
        self.assertEqual(first["created"], 2)
        self.assertEqual(process_recruitment_alerts(), {"evaluated": 0, "created": 0})
        self.assertEqual(EligibilityResult.objects.count(), 2)
        self.assertTrue(all(a.user_id for a in Alert.objects.all()))

    def test_new_jobs_profile_attention_and_email_preferences_are_honored(self):
        User.objects.filter(pk=self.user.pk).update(notification_pref_new_jobs=False)
        User.objects.filter(pk=self.other.pk).update(notification_pref_email=False)
        process_recruitment_alerts()
        self.assertFalse(Alert.objects.filter(user=self.user).exists())
        self.assertEqual(Alert.objects.get(user=self.other).email_state, "suppressed")
        Alert.objects.all().delete()
        EligibilityResult.objects.all().delete()
        Post.objects.filter(pk=self.post.pk).update(age_max=None)
        User.objects.filter(pk=self.other.pk).update(notification_pref_profile_updates=False)
        self.assertEqual(process_recruitment_alerts()["created"], 0)

    def test_private_and_closed_new_records_are_not_evaluated(self):
        for values in (
            {"review_state": "pending"},
            {"review_state": "rejected"},
            {"is_current": False},
            {"status": "cancelled"},
            {"last_date": self.today - timedelta(days=1)},
        ):
            Notification.objects.filter(pk=self.notice.pk).update(
                review_state="approved",
                is_current=True,
                status="new",
                last_date=self.today + timedelta(days=3),
            )
            Notification.objects.filter(pk=self.notice.pk).update(**values)
            self.assertEqual(process_recruitment_alerts()["created"], 0)
            self.assertEqual(EligibilityResult.objects.count(), 0)

    def test_changed_deadline_criteria_and_cancellation_alert_once_without_losing_application(self):
        original = self.tracked("applied")
        process_recruitment_alerts()
        for values in ({"last_date": self.today + timedelta(days=1)}, {"status": "cancelled"}):
            before = Alert.objects.count()
            Notification.objects.filter(pk=self.notice.pk).update(**values)
            self.assertEqual(process_recruitment_alerts()["created"], 2)
            self.assertEqual(process_recruitment_alerts()["created"], 0)
            self.assertEqual(Alert.objects.count(), before + 2)
        original.refresh_from_db()
        self.assertEqual(original.result_status, "applied")
        self.assertIsNotNone(original.applied_on)

    def test_published_corrigendum_targets_previous_candidates_not_unrelated_broadcast(self):
        original = self.tracked("applied")
        self.other_profile.is_active = False
        self.other_profile.save(update_fields=["is_active"])
        revision = Notification.objects.create(
            title="SSC corrigendum",
            url="https://ssc.gov.in/revision.pdf",
            source=self.source,
            supersedes=self.notice,
            status="corrigendum",
            review_state="pending",
            last_date=self.today + timedelta(days=4),
            age_cutoff_date=self.today,
        )
        Post.objects.create(
            notification=revision,
            post_name="Revised officer",
            confidence="high",
            needs_review=False,
        )
        publish_notification(revision.pk)
        self.assertEqual(process_recruitment_alerts()["created"], 2)
        self.assertEqual(Alert.objects.get(user=self.other).type, "new_check")
        alert = Alert.objects.get(user=self.user)
        self.assertEqual(alert.user_id, self.user.pk)
        self.assertEqual(alert.type, "corrigendum")
        self.assertEqual(alert.notification_id, revision.pk)
        original.refresh_from_db()
        self.assertEqual(original.result_status, "applied")
        self.assertEqual(process_recruitment_alerts()["created"], 0)

    def test_unowned_alert_generation_and_duplicate_keys_fail_safely(self):
        with self.assertRaises(PermissionDenied):
            emit_alert(None, "new_check", self.notice, self.post, "key", "message")
        first, created = emit_alert(self.user, "new_eligible", self.notice, self.post, "key", "one")
        again, duplicate = emit_alert(
            self.user, "new_eligible", self.notice, self.post, "key", "two"
        )
        self.assertTrue(created)
        self.assertFalse(duplicate)
        self.assertEqual(first.pk, again.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Alert.objects.create(
                user=self.other, type="new_eligible", message="duplicate", event_key=first.event_key
            )

    def test_match_command_is_explicit_and_returns_counts(self):
        output = StringIO()
        call_command("process_alerts", stdout=output)
        self.assertEqual(json.loads(output.getvalue())["created"], 2)


class AlertEmailTests(Phase8Fixtures):
    def test_profile_change_suppresses_queued_match_without_reevaluation(self):
        process_recruitment_alerts(user_id=self.user.pk)
        result = EligibilityResult.objects.get(profile=self.profile)
        Profile.objects.filter(pk=self.profile.pk).update(degree="Doctor of Philosophy")
        with patch("accounts.email.send_alert_email") as send:
            self.assertEqual(deliver_pending_alerts(user_id=self.user.pk)["suppressed"], 1)
        send.assert_not_called()
        self.assertEqual(EligibilityResult.objects.get(pk=result.pk).checked_on, result.checked_on)

    def test_operations_status_reports_aggregate_backlog(self):
        self.queue_reminder()
        output = StringIO()
        call_command("operations_status", stdout=output)
        stats = json.loads(output.getvalue())
        self.assertEqual(stats["mail"]["pending"]["count"], 1)
        self.assertEqual(stats["stuck_mail_claims"], 0)
        self.assertNotIn(self.user.email, output.getvalue())
        self.assertEqual(Alert.objects.get().email_state, "pending")

    def test_console_development_mail_does_not_print_candidate_addresses(self):
        self.queue_reminder()
        output = StringIO()
        with (
            override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"),
            redirect_stdout(output),
        ):
            self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.assertNotIn(self.user.email, output.getvalue())
        self.assertEqual(len(mail.outbox), 1)

    def test_command_failure_is_nonzero_but_does_not_retry_claimed_message(self):
        self.tracked()
        output = StringIO()
        with patch("accounts.email.send_alert_email", return_value=False) as send:
            with self.assertRaises(CommandError):
                call_command(
                    "process_reminders", send_email=True, user_id=self.user.pk, stdout=output
                )
            self.assertEqual(json.loads(output.getvalue())["email"]["failed"], 1)
            call_command(
                "process_reminders", send_email=True, user_id=self.user.pk, stdout=StringIO()
            )
            self.assertEqual(send.call_count, 1)

    def queue_reminder(self):
        self.tracked()
        process_reminders()

    def test_locmem_delivery_once_and_no_application_information_in_mail(self):
        self.tracked("applied")
        result = EligibilityResult.objects.get()
        result.application_ref = "SENSITIVE-REFERENCE"
        result.save(update_fields=["application_ref"])
        process_reminders()
        self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.assertEqual(deliver_pending_alerts()["sent"], 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertNotIn("SENSITIVE-REFERENCE", mail.outbox[0].body)
        self.assertEqual(Alert.objects.get().email_state, "sent")

    def test_failure_is_recorded_and_not_automatically_retried_or_logged_with_details(self):
        self.queue_reminder()
        with patch(
            "accounts.email.EmailMultiAlternatives.send",
            side_effect=RuntimeError("secret smtp token"),
        ) as send:
            with self.assertLogs("govmatch.email", level="ERROR") as logs:
                self.assertEqual(deliver_pending_alerts()["failed"], 1)
            self.assertNotIn("secret smtp token", " ".join(logs.output))
            self.assertEqual(deliver_pending_alerts()["failed"], 0)
            self.assertEqual(send.call_count, 1)
        self.assertEqual(Alert.objects.get().email_state, "failed")

    def test_delivery_rechecks_preference_deadline_status_and_saved_state(self):
        for case in (
            "email_off",
            "reminders_off",
            "deadline_changed",
            "closed",
            "removed",
            "dismissed",
            "private",
        ):
            with self.subTest(case=case):
                Alert.objects.all().delete()
                User.objects.filter(pk=self.user.pk).update(
                    notification_pref_email=True, notification_pref_deadlines="3d"
                )
                Notification.objects.filter(pk=self.notice.pk).update(
                    last_date=self.today + timedelta(days=3), status="new", review_state="approved"
                )
                self.queue_reminder()
                if case == "email_off":
                    User.objects.filter(pk=self.user.pk).update(notification_pref_email=False)
                elif case == "reminders_off":
                    User.objects.filter(pk=self.user.pk).update(notification_pref_deadlines="off")
                elif case == "deadline_changed":
                    Notification.objects.filter(pk=self.notice.pk).update(
                        last_date=self.today + timedelta(days=2)
                    )
                elif case == "closed":
                    Notification.objects.filter(pk=self.notice.pk).update(status="cancelled")
                elif case == "removed":
                    EligibilityResult.objects.update(result_status="pending")
                elif case == "dismissed":
                    Alert.objects.update(dismissed=True)
                elif case == "private":
                    Notification.objects.filter(pk=self.notice.pk).update(review_state="pending")
                with patch("accounts.email.send_alert_email") as send:
                    self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
                    send.assert_not_called()

    def test_interrupted_claim_is_not_sent_again(self):
        self.queue_reminder()
        Alert.objects.update(email_state="sending", email_attempted_at=timezone.now())
        with patch("accounts.email.send_alert_email") as send:
            deliver_pending_alerts()
            send.assert_not_called()

    def test_changed_recruitment_suppresses_stale_queued_match_emails(self):
        process_recruitment_alerts()
        Notification.objects.filter(pk=self.notice.pk).update(
            last_date=self.today + timedelta(days=5)
        )
        with patch("accounts.email.send_alert_email") as send:
            self.assertEqual(deliver_pending_alerts()["suppressed"], 2)
            send.assert_not_called()

    def test_explicit_reminder_command_can_send_using_test_backend(self):
        self.tracked()
        output = StringIO()
        call_command("process_reminders", send_email=True, stdout=output)
        stats = json.loads(output.getvalue())
        self.assertEqual(stats["created"], 1)
        self.assertEqual(stats["email"]["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class Phase8ConcurrencyTests(TransactionTestCase):
    def test_recheck_and_tracking_updates_share_lock_order_and_preserve_application(self):
        original = track_post(
            self.user, self.profile.pk, self.post.pk, "applied", application_ref="KEEP"
        )
        turn = counter()

        def operation(user):
            if next(turn) == 0:
                return update_tracking(user, original.pk, "saved")
            return evaluate_for_user(user, self.profile.pk, self.post.pk)

        self.parallel(operation)
        original.refresh_from_db()
        self.assertEqual(original.result_status, "saved")
        self.assertEqual(original.application_ref, "KEEP")
        self.assertIsNotNone(original.applied_on)

    def setUp(self):
        self.user = User.objects.create_user(email="race-phase8@example.invalid", password=None)
        self.profile = Profile.objects.create(
            user=self.user, dob=date(2000, 1, 1), category="General", degree="Bachelor"
        )
        self.notice = Notification.objects.create(
            review_state="approved",
            title="Race recruitment",
            url="https://ssc.gov.in/race.pdf",
            last_date=evaluation_date() + timedelta(days=1),
            age_cutoff_date=evaluation_date(),
        )
        self.post = Post.objects.create(
            notification=self.notice,
            post_name="Officer",
            age_min=18,
            age_max=30,
            required_degree="Bachelor",
            confidence="high",
        )

    def parallel(self, operation):
        barrier = Barrier(2)

        def worker():
            close_old_connections()
            try:
                user = User.objects.get(pk=self.user.pk)
                barrier.wait(timeout=20)
                return operation(user)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            return [future.result(timeout=45) for future in futures]

    def test_simultaneous_apply_uses_one_record_and_first_timestamp(self):
        rows = self.parallel(
            lambda user: track_post(user, self.profile.pk, self.post.pk, "applied")
        )
        self.assertEqual(EligibilityResult.objects.count(), 1)
        self.assertEqual(rows[0].pk, rows[1].pk)
        self.assertEqual(rows[0].applied_on, rows[1].applied_on)

    def test_simultaneous_reminders_have_one_event(self):
        track_post(self.user, self.profile.pk, self.post.pk, "saved")
        outcomes = self.parallel(lambda user: process_reminders(user_id=user.pk))
        self.assertEqual(sum(row["created"] for row in outcomes), 1)
        self.assertEqual(Alert.objects.count(), 1)

    def test_simultaneous_delivery_claims_send_one_email(self):
        Alert.objects.create(
            user=self.user,
            notification=self.notice,
            post=self.post,
            type="new_eligible",
            message="Race alert",
            email_state="pending",
        )
        with patch("accounts.email.send_alert_email", return_value=True) as send:
            outcomes = self.parallel(lambda user: deliver_pending_alerts(user_id=user.pk))
            self.assertEqual(send.call_count, 1)
        self.assertEqual(sum(row["sent"] for row in outcomes), 1)
        self.assertEqual(Alert.objects.get().email_state, "sent")
