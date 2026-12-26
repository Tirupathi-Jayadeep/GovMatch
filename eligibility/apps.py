"""Eligibility Django app configuration."""

from django.apps import AppConfig


class EligibilityConfig(AppConfig):
    """AppConfig for eligibility domain."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "eligibility"
