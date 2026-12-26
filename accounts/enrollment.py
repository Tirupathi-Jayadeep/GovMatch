"""Local registration requires fresh mailbox proof before credential assignment."""

import secrets
import uuid
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables

from accounts.email import send_otp_email
from accounts.models import PendingEnrollment, User
from accounts.security import generate_otp, revoke_all_user_sessions


def _can_enroll(user):
    return user is None or (
        user.is_active
        and not user.is_verified
        and user.role == User.Role.CANDIDATE
        and not (user.is_staff or user.is_superuser or user.google_sub or user.two_factor_enabled)
        and not user.groups.exists()
        and not user.user_permissions.exists()
    )


@sensitive_variables("code")
def _digest(enrollment, code):
    return salted_hmac(
        "govmatch.registration",
        f"{enrollment.email}:{enrollment.pk}:{enrollment.generation}:{code}",
        algorithm="sha256",
    ).hexdigest()


@sensitive_variables("code")
@transaction.atomic
def issue_enrollment(email):
    now = timezone.now()
    enrollment, _ = PendingEnrollment.objects.select_for_update().get_or_create(
        email=email, defaults={"expires_at": now}
    )
    user = User.objects.select_for_update().filter(email=email).first()
    if not _can_enroll(user):
        return None, bool(user.is_verified and user.is_active)

    now = timezone.now()
    live = enrollment.expires_at > now
    if live and (enrollment.attempts >= 5 or now < enrollment.sent_at + timedelta(seconds=30)):
        return None, False

    code = generate_otp()
    while enrollment.code_digest and secrets.compare_digest(
        enrollment.code_digest, _digest(enrollment, code)
    ):
        code = generate_otp()
    enrollment.generation = uuid.uuid4()
    enrollment.original_user_id = user.pk if user else None
    enrollment.code_digest = _digest(enrollment, code)
    enrollment.sent_at = now
    enrollment.consumed_at = None
    if not live:
        enrollment.attempts = 0
        enrollment.expires_at = now + timedelta(minutes=10)
    enrollment.save()
    transaction.on_commit(lambda: send_otp_email(email, code, "Registration"))
    return str(enrollment.generation), False


@sensitive_variables("code", "password")
@transaction.atomic
def complete_enrollment(email, generation, code, *, full_name, password):
    enrollment = PendingEnrollment.objects.select_for_update().filter(email=email).first()
    if (
        not enrollment
        or str(enrollment.generation) != generation
        or enrollment.consumed_at
        or enrollment.expires_at <= timezone.now()
        or enrollment.attempts >= 5
    ):
        return None
    if not (
        len(code) == 6
        and code.isascii()
        and code.isdigit()
        and secrets.compare_digest(enrollment.code_digest, _digest(enrollment, code))
    ):
        enrollment.attempts += 1
        enrollment.save(update_fields=["attempts"])
        return None

    user = User.objects.select_for_update().filter(email=email).first()
    if (
        enrollment.expires_at <= timezone.now()
        or not _can_enroll(user)
        or enrollment.original_user_id != (user.pk if user else None)
    ):
        return None
    validate_password(password, User(email=email, full_name=full_name))
    if user is None:
        user = User.objects.create_user(email=email, full_name=full_name, password=password)
    else:
        user.full_name = full_name
        user.set_password(password)
        user.is_verified = True
        user.otp_code = user.otp_purpose = user.otp_target = user.otp_expires_at = None
        user.otp_last_sent_at = user.reset_token = user.reset_token_expires_at = None
        user.otp_attempts = 0
        user.save(update_fields=[
            "full_name", "password", "is_verified", "otp_code", "otp_purpose", "otp_target",
            "otp_expires_at", "otp_last_sent_at", "otp_attempts", "reset_token",
            "reset_token_expires_at",
        ])
        revoke_all_user_sessions(user)
    enrollment.consumed_at = timezone.now()
    enrollment.code_digest = ""
    enrollment.save(update_fields=["consumed_at", "code_digest"])
    return user
