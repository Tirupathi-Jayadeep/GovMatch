"""User-row-locked OTP lifecycle, including destination and bounded challenge windows."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.security import generate_otp, hash_value, verify_hashed_value


@transaction.atomic
def issue_challenge(user_id, purpose, *, target=None):
    user = User.objects.select_for_update().get(pk=user_id)
    now = timezone.now()
    if not user.is_active or not user.is_verified or purpose not in {"2fa", "email_change"}:
        return user, None, "invalid_code"
    live = user.otp_expires_at is not None and user.otp_expires_at > now
    if live and user.otp_attempts >= 5:
        return user, None, "max_attempts"
    if live and user.otp_last_sent_at and (now - user.otp_last_sent_at).total_seconds() < 30:
        return user, None, "cooldown"
    code = generate_otp(6)
    user.otp_code, user.otp_purpose, user.otp_target = hash_value(code), purpose, target
    user.otp_last_sent_at = now
    if not live:
        user.otp_attempts = 0
        user.otp_expires_at = now + timedelta(minutes=10)
    user.save(
        update_fields=[
            "otp_code",
            "otp_purpose",
            "otp_target",
            "otp_last_sent_at",
            "otp_attempts",
            "otp_expires_at",
        ]
    )
    return user, code, "issued"


@transaction.atomic
def consume_challenge(user_id, code, purpose, *, target=None):
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if user is None or not user.is_active or not user.is_verified:
        return user, "invalid_code"
    if not user.otp_code or not user.otp_expires_at or timezone.now() >= user.otp_expires_at:
        return user, "otp_expired"
    if user.otp_attempts >= 5:
        return user, "max_attempts"
    if (
        purpose not in {"2fa", "email_change"}
        or user.otp_purpose != purpose
        or user.otp_target != target
    ):
        return user, "invalid_code"
    user.otp_attempts += 1
    valid = (
        len(code) == 6
        and code.isascii()
        and code.isdigit()
        and verify_hashed_value(code, user.otp_code)
    )
    if valid:
        user.otp_code = user.otp_purpose = user.otp_target = user.otp_expires_at = None
        user.otp_attempts = 0
    user.save(
        update_fields=["otp_code", "otp_purpose", "otp_target", "otp_expires_at", "otp_attempts"]
    )
    return user, "verified" if valid else "invalid_code"
