"""Alert — in-app notification for deadline reminders, new matches, and corrigenda."""

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class Alert(SQLModel, table=True):
    """An in-app alert for the user (deadline, new match, corrigendum)."""

    __tablename__ = "alerts"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    type: str = Field(max_length=30)
    # Types: new_eligible | new_check | deadline_reminder | corrigendum
    notification_id: Optional[int] = Field(default=None, foreign_key="notifications.id")
    post_id: Optional[int] = Field(default=None, foreign_key="posts.id")
    message: str = Field(max_length=500)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    dismissed: bool = Field(default=False)
