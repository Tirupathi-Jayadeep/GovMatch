"""EligibilityResult ORM model storing per-profile post verdicts and status."""

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.utils import timezone


class EligibilityResult(models.Model):
    """Stores deterministic eligibility verdict and application state for (profile, post)."""

    class Verdict(models.TextChoices):
        ELIGIBLE = "eligible", "Eligible"
        NOT_ELIGIBLE = "not_eligible", "Not Eligible"
        CHECK = "check", "Check Required"

    class ResultStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        SAVED = "saved", "Saved"
        APPLIED = "applied", "Applied"
        IGNORED = "ignored", "Ignored"

    profile = models.ForeignKey(
        "accounts.Profile",
        on_delete=models.CASCADE,
        related_name="eligibility_results",
        db_index=True,
    )
    post = models.ForeignKey(
        "recruitment.Post",
        on_delete=models.CASCADE,
        related_name="eligibility_results",
        db_index=True,
    )
    # Note: max_length=20 accommodates "not_eligible" (12 chars) strictly enforced in PostgreSQL.
    verdict = models.CharField(
        max_length=20,
        choices=Verdict.choices,
        db_index=True,
    )
    reasons = models.TextField(null=True, blank=True)
    quoted_clause = models.TextField(null=True, blank=True)
    criteria_hash = models.CharField(max_length=64, null=True, blank=True)
    checks = models.JSONField(default=list, blank=True)
    # Separate cache identity; the legacy criteria hash remains byte-compatible.
    input_hash = models.CharField(max_length=64, blank=True, default="")
    notification_seen_hash = models.CharField(max_length=64, blank=True, default="")
    checked_on = models.DateTimeField(default=timezone.now)
    last_verified = models.DateTimeField(null=True, blank=True)
    result_status = models.CharField(
        max_length=20,
        choices=ResultStatus.choices,
        default=ResultStatus.PENDING,
        db_index=True,
    )
    applied_on = models.DateTimeField(null=True, blank=True)
    application_ref = models.CharField(max_length=100, null=True, blank=True)
    application_notes = models.TextField(null=True, blank=True)

    @property
    def notice_available(self):
        notice = self.post.notification
        return (notice.review_state == "approved" and notice.is_current
                and not notice.awaiting_publication())

    @property
    def can_manage_tracking(self):
        # Keep existing application notes accessible even after withdrawal.
        return self.notice_available or bool(
            self.applied_on or self.application_ref or self.application_notes
            or self.result_status == self.ResultStatus.APPLIED
        )

    class Meta:
        db_table = "eligibility_result"
        constraints = [
            models.UniqueConstraint(fields=["profile", "post"], name="uq_profile_post"),
            models.CheckConstraint(
                check=models.Q(result_status__in=["pending", "saved", "applied", "ignored"]),
                name="valid_tracking_status",
            ),
        ]
        indexes = [
            models.Index(fields=["profile", "verdict"], name="idx_elig_profile_verdict"),
            models.Index(fields=["profile", "result_status"], name="idx_elig_profile_status"),
        ]

    def __str__(self) -> str:
        return f"Profile #{self.profile_id} -> Post #{self.post_id}: {self.verdict}"


class DecisionVersion(models.Model):
    """Recorded evidence for a decision, separate from mutable application tracking."""

    result = models.ForeignKey(
        EligibilityResult, on_delete=models.CASCADE, related_name="decision_versions",
    )
    checked_on = models.DateTimeField()
    effective_date = models.DateField(null=True)
    rule_version = models.PositiveIntegerField(null=True)
    evidence = models.JSONField(encoder=DjangoJSONEncoder)

    class Meta:
        ordering = ["-id"]
