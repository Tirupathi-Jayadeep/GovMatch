"""Source — an official job-notification publisher (e.g. SSC, RRB)."""

from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel, Relationship


class Source(SQLModel, table=True):
    """A government body that publishes job notifications."""

    __tablename__ = "sources"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, max_length=50)  # SSC, RRB_CEN, IBPS, TNPSC
    base_url: str = Field(max_length=500)
    notifications_url: str = Field(max_length=500)
    last_checked: Optional[datetime] = None
    robots_ok: bool = True
    notifications: list["Notification"] = Relationship(back_populates="source")


from app.models.notification import Notification  # noqa: E402
