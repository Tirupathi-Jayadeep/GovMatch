"""Root URL configuration for GovMatch Django foundation."""

from django.conf import settings
from django.contrib import admin
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import include, path
from django.utils import timezone


def foundation_home(request):
    """Candidate search and a short preview of public notices."""
    from django.db.models import F
    from recruitment.views import public_notifications

    db_ok = False
    db_vendor = connection.vendor
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            db_ok = cursor.fetchone() == (1,)
        latest = list(public_notifications().order_by(F("published_on").desc(nulls_last=True), "-pk")[:5])
    except DatabaseError:
        db_ok = False
        latest = []

    return render(
        request,
        "foundation_home.html",
        {
            "active_page": "home",
            "latest": latest,
            "show_system_status": settings.ENVIRONMENT != "production",
            "db_ok": db_ok,
            "db_vendor": db_vendor,
            "timezone_name": timezone.get_current_timezone_name(),
        },
    )


def health_check(request):
    """JSON health endpoint verifying PostgreSQL connectivity."""
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1" if settings.ENVIRONMENT == "production" else "SELECT version()"
            )
            value = cursor.fetchone()[0]
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    if settings.ENVIRONMENT == "production":
        return JsonResponse({"status": "ok"})
    return JsonResponse(
        {
            "status": "ok",
            "database_vendor": connection.vendor,
            "postgresql_version": value,
            "timezone": timezone.get_current_timezone_name(),
        }
    )


urlpatterns = [
    path("", foundation_home, name="foundation_home"),
    path("health/", health_check, name="health_check"),
    path("", include("recruitment.urls")),
    path("", include("eligibility.urls")),
    path("", include("notifications.urls")),
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
]
