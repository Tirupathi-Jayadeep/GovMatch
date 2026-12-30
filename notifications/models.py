"""Alert ORM model for candidate deadline, match, and corrigendum notifications."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Alert(models.Model):
    """In-app alert notifying a candidate about matches, deadlines, or corrigenda."""

    class AlertType(models.TextChoices):
        NEW_ELIGIBLE = "new_eligible", "New Eligible Match"
        NEW_CHECK = "new_check", "New Check Required"
        DEADLINE_REMINDER = "deadline_reminder", "Deadline Reminder"
        CORRIGENDUM = "corrigendum", "Corrigendum Update"
        PREPARATION = "preparation", "Preparation materials"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="alerts",
        db_index=True,
    )
    type = models.CharField(max_length=30, choices=AlertType.choices)
    notification = models.ForeignKey(
        "recruitment.Notification",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="alerts",
    )
    post = models.ForeignKey(
        "recruitment.Post",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="alerts",
    )
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(default=timezone.now)
    dismissed = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    event_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    deadline_on = models.DateField(null=True, blank=True)

    class EmailState(models.TextChoices):
        PENDING = "pending", "Pending"
        SENDING = "sending", "Claimed for delivery"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed; review required"
        SUPPRESSED = "suppressed", "Not queued"

    email_state = models.CharField(
        max_length=12, choices=EmailState.choices, default=EmailState.SUPPRESSED, db_index=True
    )
    email_attempted_at = models.DateTimeField(null=True, blank=True)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    email_claim = models.UUIDField(null=True, blank=True, editable=False)
    retry_count = models.PositiveSmallIntegerField(default=0)
    retry_after = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_alert"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "dismissed", "-created_at"], name="idx_alert_user_dismissed"
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.type}] {self.message[:60]}"


class MatchCheckpoint(models.Model):
    """Last complete sweep. Only keyed digests, never candidate attributes."""

    profiles = models.JSONField(default=dict)
    posts = models.JSONField(default=dict)
    day = models.DateField()


class DeliveryRecovery(models.Model):
    """Immutable operator evidence for explicit ambiguous-delivery resolution."""

    alert = models.ForeignKey(
        Alert, on_delete=models.SET_NULL, null=True, related_name="recoveries"
    )
    claim = models.UUIDField(null=True)
    previous_state = models.CharField(max_length=12)
    action = models.CharField(
        max_length=12,
        choices=[("retry", "Retry"), ("sent", "Confirmed sent"), ("suppress", "Suppress")],
    )
    operator = models.CharField(max_length=100)
    evidence = models.CharField(max_length=500)
    created_at = models.DateTimeField(default=timezone.now)
