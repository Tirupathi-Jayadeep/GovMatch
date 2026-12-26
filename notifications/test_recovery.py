"""Outbox crash/recovery and SQL-pagination regression coverage on PostgreSQL."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch
import uuid

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eligibility.dashboard import _filter_results, _joined_results
from eligibility.models import EligibilityResult
from notifications.models import Alert, DeliveryRecovery
from notifications.recovery import recover_delivery
from notifications.services import deliver_pending_alerts
from notifications.test_phase8 import Phase8Fixtures


class DeliveryRecoveryTests(Phase8Fixtures):
    def stuck(self, **changes):
        return Alert.objects.create(
            user=self.user,
            notification=self.notice,
            post=self.post,
            type="new_eligible",
            message="Synthetic review",
            email_state="sending",
            email_claim=uuid.uuid4(),
            email_attempted_at=timezone.now() - timedelta(hours=2),
            **changes,
        )

    def resolve(self, alert, **changes):
        arguments = {
            "expected_claim": str(alert.email_claim),
            "action": "retry",
            "operator": "test-operator",
            "evidence": "Provider confirms no acceptance; stopped worker confirmed.",
            "workers_stopped": True,
            "not_delivered": True,
        } | changes
        return recover_delivery(alert.pk, **arguments)

    def test_crash_claim_is_never_automatically_resent_and_inspection_sends_nothing(self):
        alert = self.stuck()
        output = StringIO()
        with patch("accounts.email.send_alert_email") as sender:
            self.assertEqual(deliver_pending_alerts()["sent"], 0)
            call_command("recover_alert_delivery", stdout=output)
            sender.assert_not_called()
        self.assertIn(str(alert.email_claim), output.getvalue())
        self.assertNotIn(self.user.email, output.getvalue())

    def test_recovery_requires_current_claim_evidence_stopped_workers_and_age(self):
        alert = self.stuck()
        for changes in (
            {"expected_claim": str(uuid.uuid4())},
            {"evidence": ""},
            {"operator": ""},
            {"workers_stopped": False},
            {"action": "unknown"},
            {"not_delivered": False},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.resolve(alert, **changes)
        Alert.objects.filter(pk=alert.pk).update(email_attempted_at=timezone.now())
        with self.assertRaises(ValidationError):
            self.resolve(alert)
        self.assertEqual(DeliveryRecovery.objects.count(), 0)

    def test_process_crash_after_claim_leaves_inspectable_unsent_state(self):
        self.user.notification_pref_email = True
        self.user.save()
        alert = self.stuck()
        Alert.objects.filter(pk=alert.pk).update(email_state="pending")
        with patch("accounts.email.send_alert_email", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                deliver_pending_alerts()
        alert.refresh_from_db()
        self.assertEqual(alert.email_state, "sending")
        self.assertIsNotNone(alert.email_claim)
        with patch("accounts.email.send_alert_email") as sender:
            deliver_pending_alerts()
            sender.assert_not_called()

    def test_recovery_is_audited_and_competing_old_claim_cannot_resolve_again(self):
        alert = self.stuck()
        with patch("accounts.email.send_alert_email") as sender:
            resolved = self.resolve(alert)
            sender.assert_not_called()
        self.assertEqual(resolved.email_state, "pending")
        self.assertIsNone(resolved.email_claim)
        record = DeliveryRecovery.objects.get()
        self.assertEqual(record.claim, alert.email_claim)
        self.assertEqual(record.previous_state, "sending")
        with self.assertRaises(ValidationError):
            self.resolve(alert)
        self.assertEqual(DeliveryRecovery.objects.count(), 1)

    def test_old_worker_cannot_finalize_a_replaced_claim(self):
        alert = self.stuck()
        Alert.objects.filter(pk=alert.pk).update(email_state="pending")
        self.user.notification_pref_email = True
        self.user.save()
        replacement = uuid.uuid4()

        def interrupted(*args):
            Alert.objects.filter(pk=alert.pk).update(email_claim=replacement)
            return True

        with patch("accounts.email.send_alert_email", side_effect=interrupted):
            self.assertEqual(deliver_pending_alerts()["sent"], 0)
        alert.refresh_from_db()
        self.assertEqual(alert.email_state, "sending")
        self.assertEqual(alert.email_claim, replacement)

    def test_confirmed_sent_or_suppressed_is_terminal_without_delivery(self):
        for action, state in (("sent", "sent"), ("suppress", "suppressed")):
            alert = self.stuck()
            result = self.resolve(alert, action=action)
            self.assertEqual(result.email_state, state)
            self.assertEqual(result.email_sent_at is not None, action == "sent")
        with patch("accounts.email.send_alert_email") as sender:
            deliver_pending_alerts()
            sender.assert_not_called()

    def test_account_deletion_preserves_recovery_evidence_without_blocking_deletion(self):
        alert = self.stuck()
        self.resolve(alert, action="suppress")
        self.user.delete()
        self.assertIsNone(DeliveryRecovery.objects.get().alert_id)

    def test_dashboard_common_path_uses_sql_limit_for_large_history(self):
        # Unique profile/post constraint means each history entry needs its own post.
        from recruitment.models import Post

        posts = Post.objects.bulk_create(
            [Post(notification=self.notice, post_name=f"Vacancy {i}") for i in range(85)]
        )
        EligibilityResult.objects.bulk_create(
            [
                EligibilityResult(profile=self.profile, post=post, verdict="eligible")
                for post in posts
            ]
        )
        with CaptureQueriesContext(connection) as queries:
            rows = _filter_results(_joined_results(self.user, self.profile), {}, self.today)
            self.assertFalse(isinstance(rows, list))
            self.assertEqual(len(list(rows[:20])), 20)
        self.assertEqual(len(queries), 1)
        self.assertIn("LIMIT 20", queries[0]["sql"])
