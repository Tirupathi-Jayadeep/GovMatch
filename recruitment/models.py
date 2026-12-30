"""Recruitment domain models: Source, Notification, and Post."""

from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone

from recruitment.validators import (
    pdf_location,
    safe_official_url,
    validate_official_url,
    validate_post_numbers,
)


class Source(models.Model):
    """An official government recruitment publisher (e.g., SSC, RRB, IBPS, TNPSC)."""

    name = models.CharField(max_length=50, unique=True)
    base_url = models.URLField(max_length=500)
    notifications_url = models.URLField(max_length=500)
    last_checked = models.DateTimeField(null=True, blank=True)
    robots_ok = models.BooleanField(default=True)
    code = models.CharField(max_length=16, unique=True, null=True, blank=True)
    enabled = models.BooleanField(default=True)
    last_ingestion_status = models.CharField(max_length=20, blank=True, default="")
    last_ingestion_error = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "recruitment_source"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def clean(self):
        super().clean()
        errors = {}
        for field in ("base_url", "notifications_url"):
            try:
                validate_official_url(getattr(self, field))
            except ValidationError as exc:
                errors[field] = exc.messages
        if errors:
            raise ValidationError(errors)


class Notification(models.Model):
    """An official recruitment circular/announcement, usually backed by a PDF."""

    class Status(models.TextChoices):
        NEW = "new", "New"
        REVIEWED = "reviewed", "Reviewed"
        CORRIGENDUM = "corrigendum", "Corrigendum"
        CANCELLED = "cancelled", "Cancelled"
        ERROR = "error", "Error"

    class IngestedBy(models.TextChoices):
        MANUAL = "manual", "Manual"
        SCRAPER = "scraper", "Scraper"

    class ReviewState(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    source = models.ForeignKey(
        Source,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
        db_index=True,
    )
    title = models.CharField(max_length=500)
    url = models.URLField(max_length=500)
    apply_url = models.URLField(max_length=500, null=True, blank=True)
    pdf_path = models.CharField(max_length=500, null=True, blank=True)
    raw_text = models.TextField(null=True, blank=True)
    published_on = models.DateField(null=True, blank=True)
    last_date = models.DateField(null=True, blank=True, db_index=True)
    closing_time = models.TimeField(null=True, blank=True, help_text="Official cutoff in IST")
    age_cutoff_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    ingested_by = models.CharField(
        max_length=20,
        choices=IngestedBy.choices,
        default=IngestedBy.MANUAL,
    )
    last_verified = models.DateTimeField(null=True, blank=True)
    review_state = models.CharField(
        max_length=20, choices=ReviewState.choices, default=ReviewState.PENDING, db_index=True
    )
    is_current = models.BooleanField(default=True)
    ingestion_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    content_hash = models.CharField(max_length=64, blank=True, default="")
    supersedes = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="revisions"
    )

    class Meta:
        db_table = "recruitment_notification"
        ordering = ["-last_date", "-id"]
        permissions = [("publish_notification", "Can decide recruitment publication")]
        indexes = [
            models.Index(fields=["source", "last_date"], name="idx_notif_source_lastdate"),
            models.Index(fields=["url"], name="idx_notif_url"),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self):
        super().clean()
        errors = {}
        for field in ("url", "apply_url"):
            value = getattr(self, field)
            if value:
                try:
                    validate_official_url(value)
                except ValidationError as exc:
                    errors[field] = exc.messages
        if self.published_on and self.last_date and self.last_date < self.published_on:
            errors["last_date"] = "Deadline cannot precede publication."
        if self.closing_time and not self.last_date:
            errors["closing_time"] = "An official closing time requires a closing date."
        if self.supersedes_id:
            if self.pk and self.supersedes_id >= self.pk:
                errors["supersedes"] = "A revision must refer to an earlier record."
            elif (
                Notification.objects.filter(pk=self.supersedes_id)
                .exclude(source_id=self.source_id)
                .exists()
            ):
                errors["supersedes"] = "A revision must refer to the same source."
        if self.pdf_path:
            try:
                pdf_location(self.pdf_path)
            except ValidationError as exc:
                errors["__all__"] = exc.messages
        if errors:
            raise ValidationError(errors)

    def review_fingerprint(self, posts=None):
        """Identify the notice and exact post values on which a reviewer acted."""
        import hashlib
        import json

        def values(instance):
            return [getattr(instance, field.attname) for field in instance._meta.concrete_fields
                    if field.name != "requirement_states" or instance.requirement_states]

        current_posts = self.posts.all() if posts is None else posts
        payload = [values(self), [values(post) for post in sorted(current_posts, key=lambda p: p.pk)]]
        return hashlib.sha256(json.dumps(payload, default=str).encode()).hexdigest()

    def awaiting_publication(self, today=None):
        from recruitment.deadlines import ist_now

        return bool(self.published_on and self.published_on > (today or ist_now().date()))

    def expired(self, today, clock=None):
        from recruitment.deadlines import ist_now

        return bool(self.last_date and (
            self.last_date < today or (
                self.last_date == today and self.closing_time
                and self.closing_time <= (clock or ist_now().time())
            )
        ))

    @property
    def deadline_label(self):
        if not self.last_date:
            return "Not specified"
        suffix = self.closing_time.strftime(" at %H:%M IST") if self.closing_time else ""
        return self.last_date.strftime("%d %b %Y") + suffix

    @property
    def availability(self):
        if not self.is_current:
            return "Superseded"
        if self.status == self.Status.CANCELLED:
            return "Closed"
        if self.status == self.Status.ERROR:
            return "Unavailable"
        if self.awaiting_publication():
            return "Awaiting publication"
        if self.expired(timezone.localdate()):
            return "Expired"
        return "Open" if self.last_date else "Deadline not specified"

    @property
    def official_link(self):
        return safe_official_url(self.url)

    @property
    def application_link(self):
        if self.review_state != self.ReviewState.APPROVED or self.availability in (
            "Closed",
            "Expired",
            "Unavailable",
            "Superseded",
            "Awaiting publication",
        ):
            return ""
        return safe_official_url(self.apply_url)


class Post(models.Model):
    """A single job role/vacancy inside a Notification with its own criteria."""

    class Confidence(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name="posts",
        db_index=True,
    )
    post_name = models.CharField(max_length=200)
    description = models.TextField(null=True, blank=True)
    vacancies = models.IntegerField(null=True, blank=True)
    salary = models.CharField(max_length=100, null=True, blank=True)
    age_min = models.IntegerField(null=True, blank=True)
    age_max = models.IntegerField(null=True, blank=True)
    qualification_text = models.CharField(max_length=500, null=True, blank=True)
    requirement_states = models.JSONField(
        blank=True, default=dict,
        help_text="For scraped roles, record verified blank criteria as NO_RESTRICTION or NOT_APPLICABLE. "
                  "Keys: required_branch, min_percentage, gender_restriction, state_restriction, experience.",
    )
    pathways = models.JSONField(blank=True, default=dict, help_text="Reviewed alternative routes")
    required_degree = models.CharField(max_length=100, null=True, blank=True)
    required_branch = models.CharField(max_length=100, null=True, blank=True)
    min_percentage = models.FloatField(null=True, blank=True)
    experience = models.CharField(max_length=50, null=True, blank=True)
    gender_restriction = models.CharField(max_length=20, null=True, blank=True)
    state_restriction = models.CharField(max_length=50, null=True, blank=True)
    source_clause = models.TextField(null=True, blank=True)
    source_page = models.IntegerField(null=True, blank=True)
    criteria_hash = models.CharField(max_length=64, null=True, blank=True)
    confidence = models.CharField(
        max_length=10,
        choices=Confidence.choices,
        null=True,
        blank=True,
        default=None,
        db_index=True,
    )
    needs_review = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "recruitment_post"
        indexes = [
            models.Index(fields=["needs_review", "confidence"], name="idx_post_review_conf"),
        ]

    def __str__(self) -> str:
        return f"{self.post_name} ({self.notification.title[:40]})"

    def review_fingerprint(self):
        return self.notification.review_fingerprint([self])

    def clean(self):
        super().clean()
        validate_post_numbers(self)
        from eligibility.evaluator import OPTIONAL_REQUIREMENTS

        if not isinstance(self.requirement_states, dict) or any(
            key not in OPTIONAL_REQUIREMENTS or value not in (
                "REQUIRED", "UNKNOWN", "NO_RESTRICTION", "NOT_APPLICABLE"
            ) for key, value in self.requirement_states.items()
        ):
            raise ValidationError({"requirement_states": "Invalid requirement key or state."})
        from eligibility.pathways import valid_pathways

        if self.pathways != {} and not valid_pathways(self.pathways):
            raise ValidationError({"pathways": "Incomplete or inconsistent pathway evidence."})


class PreparationResource(models.Model):
    """A staff-reviewed official reference for one post and notice version."""

    class Kind(models.TextChoices):
        SYLLABUS = "syllabus", "Syllabus"
        PATTERN = "pattern", "Exam pattern"
        GUIDE = "guide", "Preparation guide"

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="resources")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    title = models.CharField(max_length=200)
    url = models.URLField(max_length=500, validators=[validate_official_url])
    section = models.CharField(max_length=160, help_text="Page or section in the official source")
    verified_at = models.DateTimeField(null=True, editable=False)
    notice_version = models.CharField(max_length=64, editable=False, default="")
    resource_version = models.CharField(max_length=64, editable=False, default="")

    class Meta:
        ordering = ["kind", "title", "pk"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.url and not self.url.startswith("https://"):
            raise ValidationError({"url": "Use an official HTTPS link."})

    def verify(self):
        self.full_clean()
        self.notice_version = self.post.notification.review_fingerprint()
        self.resource_version = self.fingerprint()
        self.verified_at = timezone.now()

    def fingerprint(self):
        import hashlib
        import json

        fields = [self.post_id, self.kind, self.title, self.url, self.section, self.notice_version]
        return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


class IngestionRun(models.Model):
    """One source attempt, without credentials, URL query strings or raw exceptions."""

    source = models.ForeignKey(
        Source, on_delete=models.SET_NULL, null=True, related_name="ingestion_runs"
    )
    source_code = models.CharField(max_length=16)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        default="running",
        choices=[
            (value, value.title())
            for value in ("running", "success", "partial", "failed", "blocked")
        ],
    )
    stats = models.JSONField(default=dict)
    error_codes = models.JSONField(default=list)

    class Meta:
        ordering = ["-started_at", "-pk"]


class LegacyImportRun(models.Model):
    """Transactional import checkpoint; no credentials or source payloads."""

    source_sha256 = models.CharField(max_length=64, unique=True)
    policy_sha256 = models.CharField(max_length=64)
    archive_sha256 = models.CharField(max_length=64)
    state = models.CharField(
        max_length=12, default="running", choices=[("running", "Running"), ("complete", "Complete")]
    )
    created_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True)
    counts = models.JSONField(default=dict)


class LegacyImportRecord(models.Model):
    """Original identity to target mapping, including archived/evidence dispositions."""

    run = models.ForeignKey(LegacyImportRun, on_delete=models.PROTECT, related_name="records")
    source_table = models.CharField(max_length=32)
    source_id = models.CharField(max_length=64)
    disposition = models.CharField(max_length=12)
    target_model = models.CharField(max_length=64, blank=True)
    target_id = models.BigIntegerField(null=True)
    record_sha256 = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["run", "source_table", "source_id"], name="unique_legacy_source_record"
            )
        ]
