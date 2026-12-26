"""Cryptographic tokens, OTP lifecycle, rate limiting, and session helpers for GovMatch."""

from datetime import timedelta
import hashlib
import secrets
from typing import Optional
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.auth import login as django_login, logout as django_logout
from django.utils import timezone

from accounts.models import UserSession
from accounts.throttling import DatabaseRateLimiter


def generate_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP."""
    return "".join(secrets.choice("0123456789") for _ in range(length))


def generate_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)


def hash_value(raw_value: str) -> str:
    """Return SHA-256 hex digest so OTPs, reset tokens, and session tokens stay hashed in DB."""
    return hashlib.sha256(raw_value.strip().encode("utf-8")).hexdigest()


def verify_hashed_value(submitted_raw: str, stored_digest: Optional[str]) -> bool:
    """Constant-time check comparing raw input against stored SHA-256 digest."""
    if not submitted_raw or not stored_digest:
        return False
    return secrets.compare_digest(hash_value(submitted_raw), stored_digest)


def parse_device_info(user_agent: str) -> tuple[str, str]:
    """Extract readable device and browser names from a User-Agent string."""
    ua = (user_agent or "").lower()
    if "android" in ua:
        device = "Android Phone"
    elif "iphone" in ua or "ipad" in ua:
        device = "iOS Device"
    elif "macintosh" in ua or "mac os" in ua:
        device = "MacBook"
    elif "windows" in ua:
        device = "Windows PC"
    elif "linux" in ua:
        device = "Linux Workstation"
    else:
        device = "Personal Computer"

    if "edg" in ua:
        browser = "Edge"
    elif "chrome" in ua:
        browser = "Chrome"
    elif "firefox" in ua:
        browser = "Firefox"
    elif "safari" in ua:
        browser = "Safari"
    else:
        browser = "Browser"

    return device, browser


def is_safe_next_url(next_url: Optional[str]) -> bool:
    """Validate redirect target is a strictly relative path without protocol/host smuggling."""
    if not next_url:
        return False
    candidate = next_url.strip()
    if not candidate.startswith("/") or candidate.startswith("//") or "\\" in candidate:
        return False
    parsed = urlparse(candidate)
    return not parsed.scheme and not parsed.netloc



rate_limiter = DatabaseRateLimiter()


def get_client_ip(request) -> str:
    """Return remote IP address safely without trusting unverified headers."""
    return request.META.get("REMOTE_ADDR", "unknown")


def create_user_session(request, user) -> UserSession:
    """Create a hashed UserSession row and store the raw session token in Django session."""
    raw_token = generate_token(24)
    device, browser = parse_device_info(request.META.get("HTTP_USER_AGENT", ""))
    now = timezone.now()
    expires_at = now + timedelta(seconds=getattr(settings, "SESSION_COOKIE_AGE", 28800))

    user_session = UserSession.objects.create(
        user=user,
        session_token=hash_value(raw_token),
        device=device,
        browser=browser,
        last_active=now,
        expires_at=expires_at,
        is_active=True,
    )
    request.session["session_token"] = raw_token
    return user_session


def login_with_session(request, user) -> UserSession:
    """Log user in via Django auth, rotate session key, and persist hashed UserSession."""
    request._govmatch_login_managed = True
    request.session.pop("session_token", None)
    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.cycle_key()
    return create_user_session(request, user)


def revoke_session_by_raw_token(raw_token: Optional[str]) -> None:
    """Deactivate a UserSession matching the given raw session token."""
    if not raw_token:
        return
    token_hash = hash_value(raw_token)
    UserSession.objects.filter(session_token=token_hash, is_active=True).update(is_active=False)


def revoke_all_user_sessions(user) -> int:
    """Deactivate every active session belonging to the user."""
    return UserSession.objects.filter(user=user, is_active=True).update(is_active=False)


def revoke_other_user_sessions(user, current_raw_token: Optional[str]) -> int:
    """Deactivate all sessions for user except the active current session."""
    qs = UserSession.objects.filter(user=user, is_active=True)
    if current_raw_token:
        qs = qs.exclude(session_token=hash_value(current_raw_token))
    return qs.update(is_active=False)


def logout_and_revoke(request) -> None:
    """Revoke server-side UserSession and clear Django session completely."""
    raw_token = request.session.get("session_token")
    revoke_session_by_raw_token(raw_token)
    django_logout(request)
