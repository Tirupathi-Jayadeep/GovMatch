"""Custom User model extending AbstractUser for GovMatch."""

import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Custom manager treating email as the unique authentication identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set.")
        normalized_email = self.normalize_email(email).strip().lower()
        username = extra_fields.pop("username", None) or f"user_{uuid.uuid4().hex[:12]}"
        user = self.model(email=normalized_email, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        """Create and save a regular candidate user."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", User.Role.CANDIDATE)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        """Create and save an administrator superuser."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_verified", True)
        extra_fields.setdefault("role", User.Role.ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Custom GovMatch user extending Django's AbstractUser.

    Uses email as USERNAME_FIELD to preserve GovMatch's email-based login
    while retaining Django's built-in permissions, groups, and admin support.
    """

    class Role(models.TextChoices):
        CANDIDATE = "candidate", "Candidate"
        ADMIN = "admin", "Administrator"

    username = models.CharField(max_length=150, unique=True, blank=True)
    email = models.EmailField(unique=True, max_length=255)
    full_name = models.CharField(max_length=200, blank=True, default="")
    role = models.CharField(
        max_length=50,
        choices=Role.choices,
        default=Role.CANDIDATE,
        db_index=True,
    )
    is_verified = models.BooleanField(default=True)
    two_factor_enabled = models.BooleanField(default=False)

    # Security & Verification (hashed OTP & password reset tokens; never plaintext)
    otp_code = models.CharField(max_length=128, null=True, blank=True)
    otp_purpose = models.CharField(max_length=50, null=True, blank=True)
    otp_target = models.EmailField(max_length=255, null=True, blank=True)
    otp_expires_at = models.DateTimeField(null=True, blank=True)
    otp_last_sent_at = models.DateTimeField(null=True, blank=True)
    otp_attempts = models.IntegerField(default=0)
    reset_token = models.CharField(max_length=128, null=True, blank=True, db_index=True)
    reset_token_expires_at = models.DateTimeField(null=True, blank=True)

    # Google OAuth fields
    picture_url = models.URLField(max_length=500, null=True, blank=True)
    google_sub = models.CharField(max_length=100, null=True, blank=True, db_index=True)

    # Candidate notification preferences
    notification_pref_new_jobs = models.BooleanField(default=True)
    notification_pref_deadlines = models.CharField(max_length=20, default="3d")
    notification_pref_profile_updates = models.BooleanField(default=True)
    notification_pref_email = models.BooleanField(default=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        db_table = "accounts_user"
        ordering = ["-date_joined"]
        constraints = [models.UniqueConstraint(
            fields=["google_sub"], condition=models.Q(google_sub__isnull=False) & ~models.Q(google_sub=""),
            name="unique_google_subject",
        )]

    def __str__(self) -> str:
        return self.email


class AuthThrottleBucket(models.Model):
    """Shared atomic throttling state; identities are keyed HMACs, never raw IP/email."""
    key = models.CharField(max_length=64, primary_key=True)
    started_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveIntegerField(default=0)
    window_seconds = models.PositiveIntegerField(default=300)
    expires_at = models.DateTimeField(db_index=True)


class PendingEnrollment(models.Model):
    """Mailbox proof for one registration address, independent of user credentials."""

    email = models.EmailField(max_length=255, unique=True)
    original_user_id = models.PositiveBigIntegerField(null=True)
    generation = models.UUIDField(null=True)
    code_digest = models.CharField(max_length=64, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    sent_at = models.DateTimeField(null=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True)


class SensitiveActionChallenge(models.Model):
    """Single, expiring confirmation for an existing account's sensitive action."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    code_digest = models.CharField(max_length=64, blank=True)
    expires_at = models.DateTimeField()
    sent_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)


class UserSession(models.Model):
    """Server-side tracked login sessions for active candidates and admins."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions",
        db_index=True,
    )
    session_token = models.CharField(max_length=100, unique=True, db_index=True)
    device = models.CharField(max_length=100, default="Windows PC")
    browser = models.CharField(max_length=100, default="Chrome")
    last_active = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "accounts_user_session"
        ordering = ["-last_active"]
        indexes = [
            models.Index(fields=["user", "is_active"], name="idx_usersess_user_active"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} ({self.device} / {self.browser})"


class Profile(models.Model):
    """Candidate eligibility profile storing demographics, education, and category."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profiles",
        null=True,
        blank=True,
        db_index=True,
    )
    profile_name = models.CharField(max_length=100, null=True, blank=True, default="Primary Profile")
    full_name = models.CharField(max_length=100, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    dob = models.DateField()
    gender = models.CharField(max_length=20, null=True, blank=True)
    category = models.CharField(max_length=20, null=True, blank=True)
    pwd = models.BooleanField(default=False)
    ex_serviceman = models.BooleanField(default=False)
    state = models.CharField(max_length=50, null=True, blank=True)
    education_level = models.CharField(max_length=30, null=True, blank=True)
    degree = models.CharField(max_length=100, null=True, blank=True)
    branch = models.CharField(max_length=100, null=True, blank=True)
    specialization = models.CharField(max_length=200, null=True, blank=True)
    percentage = models.FloatField(null=True, blank=True)
    cgpa = models.FloatField(null=True, blank=True)
    experience = models.CharField(max_length=50, null=True, blank=True)
    work_history = models.JSONField(default=list, blank=True)
    indian_citizen = models.BooleanField(default=False)
    law_degree_date = models.DateField(blank=True, null=True)
    law_masters_date = models.DateField(blank=True, null=True)
    documented_legal_service = models.BooleanField(default=False)
    preferred_sectors = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "accounts_profile"
        indexes = [
            models.Index(fields=["user", "is_active"], name="idx_profile_user_active"),
        ]

    def __str__(self) -> str:
        label = self.full_name or self.profile_name or f"Profile #{self.pk}"
        return f"{label} ({self.category or 'Unspecified'})"

