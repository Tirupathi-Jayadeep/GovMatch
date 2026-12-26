"""Security, cryptography, OTP generation, and role-based authorization for GovMatch."""

import hashlib
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session, select

from app.database import get_session
from app.models.user import User, UserSession


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted PBKDF2-HMAC-SHA256 (600k iterations per OWASP/Finding A10)."""
    if len(password) > 128:
        raise ValueError("Password cannot exceed 128 characters.")
    salt = os.urandom(16)
    iterations = 600_000
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2:sha256:{iterations}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against stored PBKDF2 hash safely using constant-time comparison."""
    if not hashed_password or not plain_password:
        return False
    if len(plain_password) > 128:
        return False
    try:
        header, salt_hex, derived_hex = hashed_password.split("$")
        algorithm, iterations_str = header.split(":")[-2:]
        iterations = int(iterations_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(derived_hex)
        computed = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
        return secrets.compare_digest(expected, computed)
    except Exception:
        return False


def generate_otp(length: int = 6) -> str:
    """Generate a single-use 6-digit numeric OTP."""
    digits = "0123456789"
    return "".join(secrets.choice(digits) for _ in range(length))


def hash_otp(otp: str) -> str:
    """Hash an OTP code using SHA-256 for secure database storage."""
    return hashlib.sha256(otp.encode("utf-8")).hexdigest()


def get_or_create_csrf_token(request: Request) -> str:
    """Generate or retrieve cryptographically secure CSRF token bound to request session."""
    token = request.session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["_csrf_token"] = token
    return token


def validate_csrf_token(request: Request, submitted_token: Optional[str]) -> bool:
    """Verify submitted CSRF token matches active session token using constant-time comparison."""
    session_token = request.session.get("_csrf_token")
    if not session_token or not submitted_token:
        return False
    return secrets.compare_digest(str(session_token), str(submitted_token))


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter for abuse and brute-force prevention."""

    def __init__(self):
        self._attempts: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def is_allowed(self, key: str, max_attempts: int, window_seconds: int) -> tuple[bool, int]:
        """Check if action is allowed under the rate limit window. Returns (allowed, retry_after)."""
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            timestamps = self._attempts.get(key, [])
            timestamps = [t for t in timestamps if t > cutoff]
            self._attempts[key] = timestamps
            if len(timestamps) >= max_attempts:
                retry_after = int(timestamps[0] + window_seconds - now) + 1
                return False, max(1, retry_after)
            return True, 0

    def record_attempt(self, key: str):
        """Record a timestamped attempt for rate tracking."""
        now = time.time()
        with self._lock:
            if key not in self._attempts:
                self._attempts[key] = []
            self._attempts[key].append(now)

    def reset(self, key: str):
        """Reset recorded attempts for a key upon successful action."""
        with self._lock:
            self._attempts.pop(key, None)


rate_limiter = InMemoryRateLimiter()


def generate_token(nbytes: int = 24) -> str:
    """Generate a URL-safe cryptographically secure token."""
    return secrets.token_urlsafe(nbytes)


def get_current_user_from_request(request: Request, session: Session) -> Optional[User]:
    """Retrieve logged in User from session, strictly enforcing server-side session token verification (Findings A4, A9)."""
    user_info = request.session.get("user")
    if not user_info:
        return None

    # Server-side session verification is mandatory (Finding A9 / Item 3)
    session_token = request.session.get("session_token")
    if not session_token:
        request.session.clear()
        return None

    user_id = user_info.get("id")
    if not user_id:
        email = user_info.get("email")
        if not email:
            request.session.clear()
            return None
        user = session.exec(select(User).where(User.email == email)).first()
    else:
        user = session.get(User, user_id)

    if not user:
        request.session.clear()
        return None

    user_sess = session.exec(
        select(UserSession).where(
            UserSession.session_token == session_token,
            UserSession.user_id == user.id,
        )
    ).first()
    if not user_sess or not user_sess.is_active:
        # Session was deactivated or revoked server-side
        request.session.clear()
        return None

    # Check session expiry if set
    if hasattr(user_sess, "expires_at") and user_sess.expires_at:
        if datetime.now(timezone.utc) > user_sess.expires_at:
            user_sess.is_active = False
            session.add(user_sess)
            session.commit()
            request.session.clear()
            return None

    return user


def revoke_all_user_sessions(session: Session, user_id: int):
    """Revoke all active sessions for a user (e.g. on password change/reset)."""
    active_sessions = session.exec(
        select(UserSession).where(UserSession.user_id == user_id, UserSession.is_active)
    ).all()
    for s in active_sessions:
        s.is_active = False
        session.add(s)
    session.commit()


def require_user(request: Request, session: Session = Depends(get_session)) -> User:
    """Enforce authentication. Redirects to /auth/login if not logged in (Audit Finding A2)."""
    user = get_current_user_from_request(request, session)
    if not user:
        raise HTTPException(
            status_code=303,
            detail="Authentication required",
            headers={"Location": "/auth/login"},
        )
    return user


def require_candidate(request: Request, session: Session = Depends(get_session)) -> User:
    """Ensure candidate is authenticated. Redirects to /auth/login if not logged in."""
    user = get_current_user_from_request(request, session)
    if not user:
        raise HTTPException(
            status_code=303,
            detail="Authentication required",
            headers={"Location": "/auth/login"},
        )
    return user


def require_admin(request: Request, session: Session = Depends(get_session)) -> User:
    """Verify administrator authorization. Blocks unauthorized candidates with 403."""
    user = get_current_user_from_request(request, session)
    if not user or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Administrator privileges required to access this endpoint.",
        )
    return user


def parse_device_info(user_agent: str) -> tuple[str, str]:
    """Parse simplified device and browser from User-Agent without technical clutter."""
    ua = (user_agent or "").lower()
    # Device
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

    # Browser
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

