from django.contrib import admin

from notifications.models import Alert, DeliveryRecovery


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "type", "created_at", "dismissed", "read_at", "email_state")
    list_filter = ("type", "dismissed", "email_state", "created_at")
    search_fields = ("user__email", "message", "notification__title", "post__post_name")
    list_select_related = ("user", "notification", "post")
    date_hierarchy = "created_at"

    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryRecovery)
class DeliveryRecoveryAdmin(AlertAdmin):
    list_display = ("id", "alert_id", "action", "operator", "created_at")
    list_filter = ("action", "created_at")
    search_fields = ("operator",)
    list_select_related = ("alert",)
