"""Django Admin registration for custom User model."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin configuration tailored for email-authenticated GovMatch users."""

    ordering = ("-date_joined",)
    list_display = ("email", "full_name", "role", "is_verified", "is_staff", "is_active")
    list_filter = ("role", "is_verified", "two_factor_enabled", "is_staff", "is_active")
    search_fields = ("email", "full_name")

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(request, obj)

    def get_fieldsets(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_fieldsets(request, obj)
        return ((None, {"fields": ("email", "full_name", "role", "is_active", "is_verified", "two_factor_enabled", "last_login", "date_joined")}),)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_readonly_fields(request, obj)
        return tuple(field for _, options in self.get_fieldsets(request, obj) for field in options["fields"])

    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        ("GovMatch Profile", {"fields": ("full_name", "role", "is_verified", "two_factor_enabled", "picture_url", "google_sub")}),
        (
            "Notification Preferences",
            {
                "fields": (
                    "notification_pref_new_jobs",
                    "notification_pref_deadlines",
                    "notification_pref_profile_updates",
                    "notification_pref_email",
                )
            },
        ),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "full_name", "role", "password1", "password2"),
            },
        ),
    )
