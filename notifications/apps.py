"""Notifications Django app configuration."""

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """AppConfig for notifications domain."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "notifications"
