"""Django auth signals ensuring even Django Admin logins register a UserSession."""

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from accounts.security import create_user_session


@receiver(user_logged_in)
def ensure_user_session_on_login(sender, request, user, **kwargs):
    """Create a UserSession when login occurs outside custom /auth/ views (e.g. /admin/)."""
    if (
        request is not None
        and not getattr(request, "_govmatch_login_managed", False)
        and not request.session.get("session_token")
    ):
        create_user_session(request, user)
