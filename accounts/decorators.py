"""Role-based authorization decorators for GovMatch views."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponseForbidden

from accounts.models import User


def verified_user_required(view_func):
    """Require authenticated, active, verified user; redirect anonymous requests to login."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return redirect_to_login(request.get_full_path(), login_url="/auth/login")
        if not request.user.is_verified:
            return redirect_to_login("/auth/login?notice=verify_required", login_url="/auth/login")
        return view_func(request, *args, **kwargs)

    return _wrapped


def admin_required(view_func):
    """Require authenticated user with admin role; return 403 Forbidden for candidates."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_verified:
            return redirect_to_login(request.get_full_path(), login_url="/auth/login")
        if getattr(request.user, "role", None) != User.Role.ADMIN:
            return HttpResponseForbidden(
                "Access denied: Administrator privileges required to access this endpoint."
            )
        return view_func(request, *args, **kwargs)

    return _wrapped
