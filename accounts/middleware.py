"""Server-side UserSession enforcement middleware (revocation and expiry)."""

from django.contrib.auth import logout as django_logout
from django.utils import timezone

from accounts.models import UserSession
from accounts.security import hash_value


class ActiveUserSessionMiddleware:
    """Verify every authenticated request has an active, non-expired UserSession row.

    Prevents continued access using stale cookies after logout, password reset,
    password change, device revocation, or expiry.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            raw_token = request.session.get("session_token")
            if not raw_token:
                django_logout(request)
            else:
                token_hash = hash_value(raw_token)
                user_sess = UserSession.objects.filter(
                    user=user,
                    session_token=token_hash,
                ).first()

                now = timezone.now()
                if not user_sess or not user_sess.is_active:
                    django_logout(request)
                elif user_sess.expires_at is None or now >= user_sess.expires_at:
                    user_sess.is_active = False
                    user_sess.save(update_fields=["is_active"])
                    django_logout(request)
                else:
                    # Keep last_active fresh when more than 60s old to limit write amplification
                    if (now - user_sess.last_active).total_seconds() > 60:
                        user_sess.last_active = now
                        user_sess.save(update_fields=["last_active"])

        return self.get_response(request)
