from django.contrib.admin import AdminSite
from django.core.exceptions import PermissionDenied
from functools import wraps
from urllib.parse import urlencode

from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.utils.decorators import method_decorator

from accounts.security import is_safe_next_url


class GovMatchAdminSite(AdminSite):
    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        # The stock password-only admin login bypasses GovMatch OTP and throttling.
        target = request.GET.get("next", "/admin/")
        if not is_safe_next_url(target):
            target = "/admin/"
        return redirect("/auth/login?" + urlencode({"next": target}))

    def logout(self, request, extra_context=None):
        from accounts.views import logout_view

        return logout_view(request)

    def admin_view(self, view, cacheable=False):
        protected = super().admin_view(view, cacheable)

        @wraps(protected)
        def checked(request, *args, **kwargs):
            user = request.user
            if (
                user.is_authenticated
                and user.is_active
                and user.is_staff
                and not self.has_permission(request)
            ):
                raise PermissionDenied
            return protected(request, *args, **kwargs)

        return checked

    def has_permission(self, request):
        user = request.user
        return super().has_permission(request) and user.is_verified and user.role == "admin"
