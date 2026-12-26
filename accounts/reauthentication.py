"""Fresh proof for sensitive settings, checked under the user and device locks."""

from datetime import timedelta
from functools import wraps
import secrets

from django.contrib.auth.hashers import check_password
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_variables

from accounts.models import SensitiveActionChallenge, User, UserSession
from accounts.security import generate_otp, generate_token, get_client_ip, hash_value, rate_limiter


ACTIONS = ("change_email", "change_password", "toggle_2fa", "delete_account")


def limit_confirmation(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        ip_allowed, _ = rate_limiter.consume(f"settings_proof_ip:{get_client_ip(request)}", 30, 300)
        account_allowed, _ = rate_limiter.consume(f"settings_proof_user:{request.user.pk}", 15, 300)
        if not ip_allowed or not account_allowed:
            return redirect("/settings/?notice=max_attempts_exceeded")
        return view(request, *args, **kwargs)
    return wrapped


def needs_mailbox_proof(user):
    return (
        not user.has_usable_password()
        or user.two_factor_enabled
        or user.is_staff
        or user.is_superuser
        or user.role == User.Role.ADMIN
    )


def lock_current_user(request):
    user = User.objects.select_for_update().filter(
        pk=request.user.pk, is_active=True, is_verified=True,
    ).first()
    token = request.session.get("session_token")
    if user and token and UserSession.objects.select_for_update().filter(
        user=user, session_token=hash_value(token), is_active=True, expires_at__gt=timezone.now(),
    ).first():
        return user
    return None


@sensitive_variables("code")
def _digest(request, user, action, target, code):
    return salted_hmac(
        "govmatch.sensitive-action",
        repr((user.pk, user.email, user.password, user.two_factor_enabled,
              request.session["session_token"], action, target, code)),
        algorithm="sha256",
    ).hexdigest()


@sensitive_variables("code")
def issue_confirmation(request, user, action, target):
    """Caller holds the account lock and dispatches the code after commit."""
    now = timezone.now()
    challenge = SensitiveActionChallenge.objects.filter(user=user).first()
    live = challenge is not None and challenge.expires_at > now
    if live and (
        challenge.attempts >= 5 or now < challenge.sent_at + timedelta(seconds=30)
    ):
        return None
    code = generate_otp()
    if challenge is None:
        challenge = SensitiveActionChallenge(user=user)
    if not live:
        challenge.attempts = 0
        challenge.expires_at = now + timedelta(minutes=5)
    challenge.sent_at = now
    challenge.code_digest = _digest(request, user, action, target, code)
    challenge.save()
    return code


@sensitive_variables("password", "code")
def confirm_action(request, user, action, target=""):
    """Return a settings notice on denial and consume mailbox proof on success."""
    if user is None:
        return "session_expired"
    if user.has_usable_password():
        password = request.POST.get("current_password", "")
        if (
            len(password) > 128
            or not password
            or not check_password(password, user.password)
        ):
            return "invalid_current_password"
    if not needs_mailbox_proof(user):
        return None
    challenge = SensitiveActionChallenge.objects.filter(user=user).first()
    if (
        not challenge or not challenge.code_digest
        or challenge.expires_at <= timezone.now() or challenge.attempts >= 5
    ):
        return "fresh_confirmation_required"
    code = request.POST.get("current_email_code", "").strip()
    if not code:
        return "fresh_confirmation_required"
    valid = (
        len(code) == 6 and code.isascii() and code.isdigit()
        and secrets.compare_digest(challenge.code_digest, _digest(request, user, action, target, code))
    )
    challenge.attempts += 1
    if valid:
        challenge.code_digest = ""
    challenge.save(update_fields=["attempts", "code_digest"])
    return None if valid else "fresh_confirmation_required"


def email_change_binding(request, user, target):
    return _digest(request, user, "verify_email_change", target, "")


@sensitive_variables("token", "replacement")
def rotate_current_device(request, user):
    token = request.session["session_token"]
    replacement = generate_token()
    UserSession.objects.filter(user=user, session_token=hash_value(token)).update(
        session_token=hash_value(replacement)
    )
    request.session["session_token"] = replacement
