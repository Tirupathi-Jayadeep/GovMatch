"""Post — one job role within a notification."""

from typing import Optional

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel, Relationship


class Post(SQLModel, table=True):
    """A single post/role inside a notification, with its own eligibility criteria."""

    __tablename__ = "posts"

    id: Optional[int] = Field(default=None, primary_key=True)
    notification_id: int = Field(foreign_key="notifications.id")
    post_name: str = Field(max_length=200)
    description: Optional[str] = Field(default=None, sa_column=Column(Text))
    vacancies: Optional[int] = None
    salary: Optional[str] = Field(default=None, max_length=100)
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    qualification_text: Optional[str] = Field(default=None, max_length=500)
    required_degree: Optional[str] = Field(default=None, max_length=100)
    required_branch: Optional[str] = Field(default=None, max_length=100)
    min_percentage: Optional[float] = None
    experience: Optional[str] = Field(default=None, max_length=50)
    gender_restriction: Optional[str] = Field(default=None, max_length=20)
    state_restriction: Optional[str] = Field(default=None, max_length=50)
    source_clause: Optional[str] = Field(default=None, sa_column=Column(Text))
    source_page: Optional[int] = None
    criteria_hash: Optional[str] = Field(default=None, max_length=64)
    confidence: Optional[str] = Field(default=None, max_length=10)  # high | medium | low
    needs_review: bool = Field(default=False)
    notification: "Notification" = Relationship(back_populates="posts")


from app.models.notification import Notification  # noqa: E402
