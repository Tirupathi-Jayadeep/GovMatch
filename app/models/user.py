"""User model and session model for GovMatch authentication and authorization."""

from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    """Candidate or Administrator user account."""

    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=200)
    hashed_password: Optional[str] = Field(default=None, max_length=255)
    role: str = Field(default="candidate", max_length=50)  # "candidate" or "admin"
    is_verified: bool = Field(default=True)
    two_factor_enabled: bool = Field(default=False)

    # Security & Verification (OTP stored as SHA-256 hash per Finding A7)
    otp_code: Optional[str] = Field(default=None, max_length=100)
    otp_purpose: Optional[str] = Field(default=None, max_length=50)  # "registration", "reset", "2fa", "verify_email"
    otp_expires_at: Optional[datetime] = None
    otp_last_sent_at: Optional[datetime] = None
    otp_attempts: int = Field(default=0)
    reset_token: Optional[str] = Field(default=None, max_length=100)
    reset_token_expires_at: Optional[datetime] = None

    # Google OAuth fields
    picture_url: Optional[str] = Field(default=None, max_length=500)
    google_sub: Optional[str] = Field(default=None, index=True, max_length=100)

    # Candidate Notification Preferences
    notification_pref_new_jobs: bool = Field(default=True)
    notification_pref_deadlines: str = Field(default="3d", max_length=20)  # "1d", "3d", "7d", "off"
    notification_pref_profile_updates: bool = Field(default=True)
    notification_pref_email: bool = Field(default=True)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_login: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserSession(SQLModel, table=True):
    """Active candidate sessions and login activity."""

    __tablename__ = "user_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    session_token: str = Field(index=True, unique=True, max_length=100)
    device: str = Field(default="Windows PC", max_length=100)
    browser: str = Field(default="Chrome", max_length=100)
    last_active: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None
    is_active: bool = Field(default=True)
