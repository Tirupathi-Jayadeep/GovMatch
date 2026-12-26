"""A fictional candidate, a reviewed real notice and an isolated SMTP receiver."""

import json
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import Profile, User
from eligibility.models import EligibilityResult
from eligibility.tracking import track_post
from notifications.services import deliver_pending_alerts
from notifications.test_candidate_cycle import mailbox
from recruitment.models import Notification, Post, Source
from recruitment.review import publish_notification


@override_settings(ENVIRONMENT="development", DB_IS_LOCAL=True)
class CounselDelivery(TestCase):
    def cycle(self):
        out = StringIO()
        call_command("candidate_cycle", target="development", stdout=out)
        result = json.loads(out.getvalue())
        self.assertFalse(result["delivery_enabled"])
        self.assertEqual(result["status"], "ok")
        return result

    @patch("django.utils.timezone.now", return_value=datetime(
        2026, 12, 29, 10, tzinfo=ZoneInfo("Asia/Kolkata")
    ))
    def test_isolated_match_deadline_and_simulated_cancellation(self, now):
        source = Source.objects.create(name="UPSC", code="UPSC")
        call_command("stage_upsc_15_2026", stage=True, stdout=StringIO())
        Post.objects.update(confidence="high", needs_review=False)
        post = Post.objects.get()
        original = publish_notification(post.notification_id)
        user = User.objects.create_user(email="counsel@example.invalid", password=None)
        user.notification_pref_email = True
        user.notification_pref_deadlines = "3d"
        user.save()
        profile = Profile.objects.create(
            user=user, dob=date(1992, 5, 1), category="General", indian_citizen=True,
            law_degree_date=date(2015, 1, 1), documented_legal_service=True,
            work_history=[dict(start="2016-01-01", end="2024-01-01",
                               kind="professional", area="judicial")],
        )
        with TemporaryDirectory() as folder, self.settings(
            INGESTION_LOG_PATH=Path(folder) / "run.log"
        ), mailbox() as received:
            self.assertEqual(self.cycle()["matches"]["created"], 1)
            self.assertEqual(EligibilityResult.objects.get().verdict, "eligible")
            self.assertFalse(received)
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["sent"], 1)
            track_post(user, profile.pk, post.pk, status="saved")
            self.assertEqual(self.cycle()["reminders"]["created"], 1)
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["sent"], 1)
            notice = Notification.objects.create(
                source=source, title="Simulated cancellation for delivery test",
                url=original.url, supersedes=original, status="cancelled",
            )
            Post.objects.create(notification=notice, post_name=post.post_name, confidence="high")
            publish_notification(notice.pk)
            self.assertEqual(self.cycle()["matches"]["created"], 1)
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["sent"], 1)
            repeat = self.cycle()
            self.assertEqual(repeat["matches"]["created"], 0)
            self.assertEqual(repeat["reminders"]["created"], 0)
            self.assertEqual(deliver_pending_alerts(versioned_only=True)["sent"], 0)
            self.assertEqual(len(received), 3)
            for message, expected in zip(received, ("Assistant Legislative Counsel",
                                                    "Deadline reminder", "cancel")):
                self.assertEqual(message["To"], user.email)
                self.assertIn(expected.lower(), message.get_body(("plain",)).get_content().lower())
