"""Exercise the candidate journey using only Django's in-memory mailbox."""

from datetime import time, timedelta
from unittest.mock import patch

from django.core import mail
from django.utils import timezone

from notifications.models import Alert, DeliveryRecovery
from notifications.recovery import recover_delivery
from notifications.services import (
    _revision_identity,
    deliver_pending_alerts,
    process_recruitment_alerts,
    process_reminders,
)
from notifications.test_phase8 import Phase8Fixtures
from recruitment.models import Notification, Post
from recruitment.review import publish_notification


class DeliveryJourneyTests(Phase8Fixtures):
    def test_revision_to_loopback_once_for_tracking_owner(self):
        import os
        from time import perf_counter

        from notifications.test_candidate_cycle import mailbox

        self.tracked("applied")
        with mailbox() as received:
            start = perf_counter()
            revision = self.revision()
            published = perf_counter()
            self.assertEqual(self.sweep(), 1)
            queued = perf_counter()
            self.assertEqual(deliver_pending_alerts()["sent"], 1)
            delivered = perf_counter()
            self.assertEqual(self.sweep(), 0)
            self.assertEqual(deliver_pending_alerts()["sent"], 0)
            self.assertEqual(len(received), 1)
            message, = received
            self.assertEqual(str(message["To"]), self.user.email)
            body = message.get_body(preferencelist=("plain",)).get_content()
            self.assertIn(revision.deadline_label, body)
            self.assertIn(revision.url, body)
            if os.getenv("GOVMATCH_MEASURE_DELIVERY") == "1":
                print(f"Fixture through publication {(published-start)*1000:.1f} ms, "
                      f"queue {(queued-published)*1000:.1f} ms, "
                      f"loopback {(delivered-queued)*1000:.1f} ms, "
                      f"total {(delivered-start)*1000:.1f} ms")

    def sweep(self):
        return process_recruitment_alerts(user_id=self.user.pk)["created"]

    def revision(self):
        notice = Notification.objects.create(
            title="Two revised posts",
            source=self.source,
            url="https://ssc.gov.in/change.pdf",
            supersedes=self.notice,
            status="corrigendum",
            last_date=self.today + timedelta(days=2),
            closing_time=time(16),
        )
        for name in ("Officer", "Technician"):
            Post.objects.create(
                notification=notice, post_name=name, confidence="high", needs_review=False
            )
        return publish_notification(notice.pk)

    def failed_attempt(self):
        with patch("accounts.email.EmailMultiAlternatives.send", return_value=0):
            self.assertEqual(deliver_pending_alerts()["failed"], 1)
        self.assertEqual(deliver_pending_alerts()["sent"], 0)
        failed = Alert.objects.get(email_state="failed")
        Alert.objects.filter(pk=failed.pk).update(
            email_attempted_at=timezone.now() - timedelta(hours=2)
        )
        return failed

    def retry(self, failed):
        recover_delivery(
            failed.pk, expected_claim=str(failed.email_claim), action="retry",
            operator="fixture", evidence="Local backend accepted zero messages",
            workers_stopped=True, not_delivered=True,
        )

    def test_match_reminder_recovery_and_revised_deadline_one_message_each(self):
        self.assertEqual(self.sweep(), 1)
        self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.tracked("saved")
        self.assertEqual(process_reminders()["created"], 1)
        failed = self.failed_attempt()
        self.retry(failed)
        self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.assertEqual(DeliveryRecovery.objects.get().claim, failed.email_claim)
        self.assertEqual(process_reminders()["created"], 0)
        revision = self.revision()
        self.assertEqual(self.sweep(), 1)
        self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(deliver_pending_alerts()["sent"], 0)
        self.assertEqual(len(mail.outbox), 3)
        for message in mail.outbox:
            self.assertEqual(message.to, [self.user.email])
        self.assertIn(self.post.post_name, mail.outbox[0].body)
        self.assertIn("Deadline reminder", mail.outbox[1].body)
        self.assertIn(revision.deadline_label, mail.outbox[2].body)
        self.assertIn(revision.url, mail.outbox[2].body)

    def test_retry_suppresses_superseded_reminder(self):
        self.tracked("applied")
        process_reminders()
        failed = self.failed_attempt()
        self.revision()
        self.retry(failed)
        self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
        self.assertFalse(mail.outbox)

    def test_changed_revision_suppresses_queued_copy_and_groups_all_posts(self):
        self.tracked("applied")
        revision = self.revision()
        for edit in (
            lambda: revision.posts.update(age_max=40),
            lambda: Notification.objects.filter(pk=revision.pk).update(
                apply_url="https://ssc.gov.in/amended"
            ),
            lambda: Notification.objects.filter(pk=revision.pk).update(status="cancelled"),
        ):
            self.assertEqual(self.sweep(), 1)
            edit()
            self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
        self.assertEqual(self.sweep(), 1)
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(deliver_pending_alerts()["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("cancelled", mail.outbox[0].body)

    def test_deleted_parent_history_no_longer_authorizes_queued_revision(self):
        self.tracked()
        self.revision()
        self.assertEqual(self.sweep(), 1)
        self.profile.delete()
        self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
        self.assertFalse(mail.outbox)

    def test_sweep_reads_revision_snapshot_once_and_delivery_rechecks(self):
        self.tracked()
        self.tracked(user=self.other, profile=self.other_profile)
        self.revision()
        with patch("notifications.services._revision_identity", wraps=_revision_identity) as read:
            self.assertEqual(process_recruitment_alerts()["created"], 2)
            self.assertEqual(read.call_count, 1)
            self.assertEqual(deliver_pending_alerts()["sent"], 2)
            self.assertEqual(read.call_count, 3)
