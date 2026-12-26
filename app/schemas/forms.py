"""Pydantic Form Validation Models for GovMatch (Finding E4).

Enforces field-level validation, type coercion, and domain bounds (ge/le,
date ranges, length constraints, category enums).
"""

from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class CandidateProfileForm(BaseModel):
    """Form validation model for Candidate Profile updates."""

    full_name: str = Field(..., min_length=2, max_length=100, description="Full legal name of candidate")
    dob: date = Field(..., description="Date of birth")
    gender: Optional[Literal["Male", "Female", "Other"]] = None
    category: Optional[Literal["General", "EWS", "OBC", "SC", "ST"]] = None
    pwd: bool = False
    ex_serviceman: bool = False
    state: Optional[str] = Field(None, max_length=50)
    education_level: Optional[str] = Field(None, max_length=50)
    degree: Optional[str] = Field(None, max_length=100)
    branch: Optional[str] = Field(None, max_length=100)
    specialization: Optional[str] = Field(None, max_length=200)
    percentage: Optional[float] = Field(None, ge=0.0, le=100.0, description="Aggregate marks percentage (0.0 to 100.0)")
    cgpa: Optional[float] = Field(None, ge=0.0, le=10.0, description="CGPA on 10-point scale (0.0 to 10.0)")
    experience: Optional[str] = Field(None, max_length=50)

    @field_validator("dob")
    @classmethod
    def validate_dob_range(cls, v: date) -> date:
        today = date.today()
        # Candidate must be at least 15 years old and not over 80 years old
        min_dob = date(1940, 1, 1)
        max_dob = date(today.year - 15, today.month, today.day)
        if not (min_dob <= v <= max_dob):
            raise ValueError(f"Date of birth must represent an age between 15 and 80 years ({min_dob} to {max_dob}).")
        return v

    @field_validator("full_name")
    @classmethod
    def validate_non_empty_name(cls, v: str) -> str:
        clean = v.strip()
        if len(clean) < 2:
            raise ValueError("Full name must be at least 2 characters long.")
        return clean


class PasswordChangeForm(BaseModel):
    """Form validation model for password updates."""

    current_password: str = Field(default="", max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("confirm_password")
    @classmethod
    def passwords_match(cls, v: str, info) -> str:
        if "new_password" in info.data and v != info.data["new_password"]:
            raise ValueError("Passwords do not match.")
        return v


class RegistrationForm(BaseModel):
    """Form validation model for candidate registration."""

    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean = v.strip().lower()
        if "@" not in clean or "." not in clean.split("@")[-1]:
            raise ValueError("Invalid email format.")
        return clean

