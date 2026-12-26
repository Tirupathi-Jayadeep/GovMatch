from datetime import date, datetime, time
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase

from accounts.models import Profile, User
from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.services import evaluate_for_user, result_is_stale
from eligibility.tracking import track_post
from notifications.models import Alert
from notifications.services import _email_allowed, process_reminders
from recruitment.management.commands.stage_upsc_15_2026 import PATHWAYS
from recruitment.models import Notification, Post, Source
from recruitment.review import publish_notification


class OfficialReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.source = Source.objects.create(
            name="UPSC", base_url="https://upsc.gov.in/", enabled=False,
            notifications_url="https://upsc.gov.in/",
        )
        cls.user = User.objects.create_user(email="routes@example.invalid", password=None)
        cls.user.notification_pref_deadlines = "3d"
        cls.user.notification_pref_email = True
        cls.user.save()
        cls.profile = Profile.objects.create(
            user=cls.user, dob=date(1998, 1, 1), degree="LL.M.", category="General",
            experience="5 years",
        )

    def setUp(self):
        self.client.force_login(self.user)

    def stage(self):
        call_command("stage_upsc_15_2026", stage=True, stdout=StringIO())
        return Post.objects.select_related("notification").get()

    def test_staging_is_review_only_idempotent_and_validated(self):
        call_command("stage_upsc_15_2026", stdout=StringIO())
        self.assertFalse(Notification.objects.exists())
        post = self.stage()
        self.assertEqual(self.stage().pk, post.pk)
        self.source.refresh_from_db()
        self.assertFalse(self.source.enabled)
        self.assertEqual(post.notification.review_state, "pending")
        self.assertTrue(post.needs_review)
        self.assertNotContains(self.client.get("/dashboard/discover/"), "26121501212")
        with self.assertRaises(ValidationError):
            publish_notification(post.notification_id)
        post.pathways["routes"][0]["years"] = False
        with self.assertRaises(ValidationError):
            post.full_clean()

    def test_reviewer_preview_does_not_publish_or_save_sample_data(self):
        from eligibility.models import EligibilityResult

        post = self.stage()
        url = f"/admin/review/{post.pk}/preview/"
        self.assertEqual(self.client.get(url).status_code, 403)
        admin = User.objects.create_superuser(email="review@example.invalid", password=None)
        self.client.force_login(admin)
        self.assertContains(self.client.get(url), "Test a sample profile")
        response = self.client.post(url, {
            "dob": "1998-01-01", "category": "obc", "experience": "60 months",
        })
        self.assertContains(response, "duration sufficient")
        self.assertContains(response, "below minimum")
        self.assertEqual(Profile.objects.count(), 1)
        self.assertFalse(EligibilityResult.objects.exists())
        self.assertEqual(Notification.objects.get().review_state, "pending")

    def test_conditional_paths_are_not_combined(self):
        notice = NotificationInput(date(2027, 1, 1), date(2027, 1, 1))
        post = PostInput(notification=notice, confidence="high", pathways=PATHWAYS)
        profile = ProfileInput(dob=date(1998, 1, 1), category="OBC", experience="60 months")
        decision = Evaluator().evaluate(profile, post, today=date(2026, 12, 21))
        self.assertEqual(decision.verdict, "check")
        checks = {c.criterion: c.reason for c in decision.checks}
        self.assertIn("43", checks["age"])
        self.assertIn("falls short", checks["alternative 1"])
        self.assertIn("duration sufficient", checks["alternative 4"])
        self.assertNotIn("Minimum age", checks["alternative 4"])
        self.assertIn("below minimum", checks["alternative 6"])
        self.assertIn("26091202226", decision.quoted_clause)

    def test_dashboard_and_alerts_at_exact_ist_cutoff(self):
        post = self.stage()
        Post.objects.filter(pk=post.pk).update(confidence="high", needs_review=False)
        notice = publish_notification(post.notification_id)
        before = datetime(2027, 1, 1, 17, 59, tzinfo=ZoneInfo("Asia/Kolkata"))
        with patch("django.utils.timezone.now", return_value=before):
            self.client.force_login(self.user)
            response = self.client.get("/dashboard/discover/")
            self.assertContains(response, "26121501212")
            self.assertContains(response, "18:00 IST")
            self.assertContains(response, "duration sufficient")
            self.assertEqual(response.context["counts"]["check"], 1)
            self.assertEqual(notice.availability, "Open")
            result = track_post(self.user, self.profile.pk, post.pk, "saved")
            self.assertFalse(result_is_stale(result))
            self.assertEqual(process_reminders()["created"], 1)
            alert = Alert.objects.select_related("notification", "user", "post").get()
            self.assertIn("18:00 IST", alert.message)
            self.assertTrue(_email_allowed(alert))
            alert.notification.closing_time = time(19)
            self.assertFalse(_email_allowed(alert))
            alert.notification.closing_time = time(18)
        with patch("django.utils.timezone.now", return_value=before.replace(hour=18, minute=0)):
            self.assertEqual(notice.availability, "Expired")
            self.assertFalse(notice.application_link)
            self.assertTrue(result_is_stale(result))
            self.assertFalse(_email_allowed(alert))
            self.assertNotContains(self.client.get("/dashboard/discover/"), "26121501212")
            self.assertEqual(self.client.get("/notifications/json?availability=open").json()["count"], 0)
            self.assertEqual(self.client.get("/notifications/json?availability=expired").json()["count"], 1)
            updated = evaluate_for_user(self.user, self.profile.pk, post.pk)
            self.assertEqual(updated.verdict, "not_eligible")
            self.assertIn("18:00 IST", updated.reasons)
