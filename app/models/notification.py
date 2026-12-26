"""Notification — an official recruitment announcement."""

from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel, Relationship


class Notification(SQLModel, table=True):
    """A single job notification, usually distributed as a PDF."""

    __tablename__ = "notifications"

    id: Optional[int] = Field(default=None, primary_key=True)
    source_id: Optional[int] = Field(default=None, foreign_key="sources.id")
    title: str = Field(max_length=500)
    url: str = Field(max_length=500)  # Official notification URL
    apply_url: Optional[str] = Field(default=None, max_length=500)  # Direct application link
    pdf_path: Optional[str] = Field(default=None, max_length=500)
    raw_text: Optional[str] = Field(default=None)  # Extracted PDF text
    published_on: Optional[date] = None
    last_date: Optional[date] = None  # Application deadline
    age_cutoff_date: Optional[date] = None  # Date for age calculation
    status: str = Field(default="new", max_length=20)
    # status values: new | reviewed | corrigendum | cancelled | error
    ingested_by: str = Field(default="manual", max_length=20)
    # ingested_by values: manual | scraper
    last_verified: Optional[datetime] = None
    source: "Source" = Relationship(back_populates="notifications")
    posts: list["Post"] = Relationship(back_populates="notification")


# Import Post and Source here to avoid circular reference in type hints
from app.models.post import Post  # noqa: E402
from app.models.source import Source  # noqa: E402
