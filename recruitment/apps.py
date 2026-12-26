"""Recruitment Django app configuration."""

from django.apps import AppConfig


class RecruitmentConfig(AppConfig):
    """AppConfig for recruitment domain."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "recruitment"
