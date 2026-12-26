"""Phase 3 tests for notifications app (Alert) on PostgreSQL."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from notifications.models import Alert
from recruitment.models import Notification, Post


User = get_user_model()


class AlertModelTests(TestCase):
    """Verify Alert creation, nullable FKs, indexes, and cascade behavior."""

    def test_alert_creation_requires_owner_with_optional_references_and_user_scoping(self):
        """Every new alert has an owner; document/post references remain optional."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            Alert.objects.create(user=None, type=Alert.AlertType.CORRIGENDUM, message="Unowned")
        user = User.objects.create_user(email="alertuser@example.com", password="Password123!")
        system_alert = Alert.objects.create(
            user=user,
            type=Alert.AlertType.CORRIGENDUM,
            notification=None,
            post=None,
            message="System-wide notice update.",
        )
        self.assertFalse(system_alert.dismissed)
        self.assertTrue(timezone.is_aware(system_alert.created_at))

        notif = Notification.objects.create(review_state="approved", title="TNPSC Group IV", url="https://www.tnpsc.gov.in/g4.pdf")
        post = Post.objects.create(notification=notif, post_name="Junior Assistant")

        user_alert = Alert.objects.create(
            user=user,
            type=Alert.AlertType.NEW_ELIGIBLE,
            notification=notif,
            post=post,
            message="You are eligible for Junior Assistant!",
        )
        self.assertEqual(user.alerts.count(), 2)
        self.assertEqual(notif.alerts.count(), 1)
        self.assertEqual(post.alerts.count(), 1)

        # Deleting Post cascades to Alert pointing at that Post, leaving system_alert untouched
        post.delete()
        self.assertFalse(Alert.objects.filter(pk=user_alert.pk).exists())
        self.assertTrue(Alert.objects.filter(pk=system_alert.pk).exists())

    def test_user_delete_cascades_to_alerts(self):
        """Deleting User cascades to their Alert rows."""
        user = User.objects.create_user(email="delalert@example.com", password="Password123!")
        alert = Alert.objects.create(
            user=user,
            type=Alert.AlertType.DEADLINE_REMINDER,
            message="Closes in 3 days",
        )
        user.delete()
        self.assertFalse(Alert.objects.filter(pk=alert.pk).exists())

    def test_alert_postgres_index_exists(self):
        """Verify declared alert index exists in PostgreSQL."""
        with connection.cursor() as cur:
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'notifications_alert'"
            )
            idxs = {row[0] for row in cur.fetchall()}
        self.assertIn("idx_alert_user_dismissed", idxs)
