from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class EligibilityResult(SQLModel, table=True):
    """Stores the eligibility verdict for a profile against a post (Finding E1)."""

    __tablename__ = "eligibility_results"
    __table_args__ = (
        UniqueConstraint("profile_id", "post_id", name="uq_profile_post"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    profile_id: int = Field(foreign_key="profiles.id", index=True)
    post_id: int = Field(foreign_key="posts.id", index=True)
    verdict: str = Field(max_length=10)
    # eligible | not_eligible | check
    reasons: Optional[str] = Field(default=None, max_length=1000)
    quoted_clause: Optional[str] = Field(default=None, max_length=500)
    criteria_hash: Optional[str] = Field(default=None, max_length=64)
    checked_on: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_verified: Optional[datetime] = None
    result_status: str = Field(default="pending", max_length=20)
    # Status values: pending | saved | applied | ignored
    applied_on: Optional[datetime] = None
    application_ref: Optional[str] = Field(default=None, max_length=100)
    application_notes: Optional[str] = Field(default=None, max_length=500)
