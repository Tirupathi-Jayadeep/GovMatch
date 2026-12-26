"""Security headers middleware including Content Security Policy (Phase 4)."""

from django.utils.cache import patch_cache_control, patch_vary_headers


class SecurityHeadersMiddleware:
    """Attach security headers and strict CSP to every HTTP response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        user = getattr(request, "user", None)
        sensitive = request.path.startswith(
            (
                "/auth/",
                "/profiles",
                "/settings",
                "/dashboard",
                "/applications",
                "/alerts",
                "/eligibility",
                "/admin",
            )
        )
        if sensitive or user is not None and user.is_authenticated:
            patch_cache_control(response, private=True, no_store=True, max_age=0, no_cache=True)
            patch_vary_headers(response, ("Cookie",))
        if request.path.startswith("/auth/"):
            response["Referrer-Policy"] = "no-referrer"
        response.setdefault(
            "Content-Security-Policy",
            (
                "default-src 'self'; "
                "base-uri 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: https:; "
                "font-src 'self'; "
                "form-action 'self' https://accounts.google.com; "
                "frame-ancestors 'none'"
            ),
        )
        return response
