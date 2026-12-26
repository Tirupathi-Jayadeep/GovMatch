"""User profile — the single-person configuration for eligibility checks."""

from datetime import date
from typing import Optional

from sqlmodel import Field, SQLModel
from sqlalchemy import Text


class Profile(SQLModel, table=True):
    """Stored eligibility profile for the (initially single) user."""

    __tablename__ = "profiles"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)
    profile_name: Optional[str] = Field(default="Primary Profile", max_length=100)
    full_name: Optional[str] = Field(default=None, max_length=100)
    is_active: bool = Field(default=True)
    dob: date
    gender: Optional[str] = Field(default=None, max_length=20)
    category: Optional[str] = Field(default=None, max_length=10)  # General / OBC / SC / ST
    pwd: bool = False
    ex_serviceman: bool = False
    state: Optional[str] = Field(default=None, max_length=50)
    education_level: Optional[str] = Field(default=None, max_length=30)
    degree: Optional[str] = Field(default=None, max_length=100)
    branch: Optional[str] = Field(default=None, max_length=100)
    specialization: Optional[str] = Field(default=None, max_length=200)
    percentage: Optional[float] = Field(default=None)
    cgpa: Optional[float] = Field(default=None)
    experience: Optional[str] = Field(default=None, max_length=50)
    preferred_sectors: Optional[str] = Field(default=None, sa_column=Text())
