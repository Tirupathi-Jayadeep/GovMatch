"""Recruitment management with role, model permissions and validated editing."""

import uuid

from django.contrib import admin
from django.db import transaction
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from recruitment.forms import NotificationAdminForm
from recruitment.models import IngestionRun, Notification, Post, PreparationResource, Source
from recruitment.validators import pdf_location
from recruitment.views import recruitment_admin


def _return_to_review(notice_ids):
    Notification.objects.filter(pk__in=notice_ids).update(
        review_state=Notification.ReviewState.PENDING, last_verified=None,
    )


class RecruitmentPermissions:
    def has_module_permission(self, request):
        return recruitment_admin(request.user) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return recruitment_admin(request.user) and super().has_view_permission(request, obj)

    def has_add_permission(self, request, obj=None):
        return recruitment_admin(request.user) and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return recruitment_admin(request.user) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return recruitment_admin(request.user) and super().has_delete_permission(request, obj)


@admin.register(PreparationResource)
class PreparationResourceAdmin(RecruitmentPermissions, admin.ModelAdmin):
    list_display = ("title", "post", "kind", "verified_at")
    readonly_fields = ("verified_at",)
    raw_id_fields = ("post",)
    fieldsets = ((None, {
        "fields": ("post", "kind", "title", "url", "section", "verified_at"),
        "description": "Saving confirms you verified this official resource for this exact post "
                       "and current notice. Review again after any change to the notice.",
    }),)

    def save_model(self, request, obj, form, change):
        obj.verify()
        super().save_model(request, obj, form, change)


@admin.register(Source)
class SourceAdmin(RecruitmentPermissions, admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "enabled",
        "robots_ok",
        "last_checked",
        "last_ingestion_status",
        "notification_records",
    )
    search_fields = ("name", "base_url")
    list_filter = ("enabled", "robots_ok", "last_ingestion_status")
    readonly_fields = (
        "last_checked",
        "last_ingestion_status",
        "last_ingestion_error",
        "notification_records",
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(notification_count=Count("notifications"))

    @admin.display(description="Notifications")
    def notification_records(self, obj):
        if not obj.pk:
            return "Save the source first."
        return format_html(
            '<a href="{}?source__id__exact={}">{} notifications</a>',
            reverse("admin:recruitment_notification_changelist"),
            obj.pk,
            obj.notification_count,
        )


class PostInline(RecruitmentPermissions, admin.StackedInline):
    model = Post
    extra = 0
    show_change_link = True
    readonly_fields = ("criteria_hash", "confidence", "needs_review")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("notification")

    def has_add_permission(self, request, obj=None):
        return recruitment_admin(request.user) and admin.StackedInline.has_add_permission(
            self, request, obj
        )


@admin.register(Notification)
class NotificationAdmin(RecruitmentPermissions, admin.ModelAdmin):
    form = NotificationAdminForm
    list_display = (
        "title",
        "source",
        "status",
        "availability",
        "last_date",
        "published_on",
        "post_records",
    )
    list_filter = ("source", "status", "ingested_by", "review_state", "is_current", "last_date")
    search_fields = ("title", "posts__post_name", "source__name")
    date_hierarchy = "published_on"
    list_select_related = ("source",)
    readonly_fields = (
        "ingested_by",
        "last_verified",
        "raw_text",
        "stored_pdf",
        "post_records",
        "review_state",
        "is_current",
        "ingestion_key",
        "content_hash",
    )
    exclude = ("pdf_path",)
    inlines = (PostInline,)
    autocomplete_fields = ("supersedes",)

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj and obj.ingested_by == "scraper":
            return (*fields, "title", "source", "url", "pdf_upload", "published_on")
        return fields

    @admin.display(description="PDF upload")
    def pdf_upload(self, obj):
        return "Ingested PDFs are immutable. A changed official document is ingested as a revision."

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(post_count=Count("posts", distinct=True))

    @admin.display(description="Posts")
    def post_records(self, obj):
        if not obj.pk:
            return "Save the notification first."
        return format_html(
            '<a href="{}?notification__id__exact={}">{} posts</a>',
            reverse("admin:recruitment_post_changelist"),
            obj.pk,
            obj.post_count,
        )

    @admin.display(description="Stored PDF")
    def stored_pdf(self, obj):
        if not obj.pk or not obj.pdf_path:
            return "No PDF stored."
        return format_html(
            '<a href="{}">Download PDF</a>', reverse("recruitment:pdf", args=[obj.pk])
        )

    def save_model(self, request, obj, form, change):
        if change:
            list(Post.objects.select_for_update().filter(notification_id=obj.pk).order_by("pk"))
            current = Notification.objects.select_for_update().get(pk=obj.pk)
            obj.is_current = current.is_current
            obj.review_state = current.review_state
            obj.last_verified = current.last_verified
            if form.has_changed():
                obj.review_state = Notification.ReviewState.PENDING
                obj.last_verified = None
                Post.objects.filter(notification_id=obj.pk).update(needs_review=True)
        upload = form.cleaned_data.get("pdf_upload")
        if upload:
            name = f"{uuid.uuid4().hex}.pdf"
            destination = pdf_location(name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
            obj.pdf_path = name
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        changed = [child for child in formset.forms if child.has_changed()]
        for child in changed:
            child.instance.needs_review = True
        super().save_formset(request, form, formset, change)
        if changed:
            _return_to_review([form.instance.pk])


class ReviewFilter(admin.SimpleListFilter):
    title = "review queue"
    parameter_name = "review"

    def lookups(self, request, model_admin):
        return [("pending", "Needs review or low confidence")]

    def queryset(self, request, queryset):
        from django.db.models import Q

        if self.value() == "pending":
            return queryset.filter(Q(needs_review=True) | Q(confidence="low"))
        return queryset


@admin.register(Post)
class PostAdmin(RecruitmentPermissions, admin.ModelAdmin):
    list_display = ("post_name", "notification_record", "vacancies", "confidence", "needs_review")
    search_fields = ("post_name", "notification__title", "qualification_text")
    list_filter = (ReviewFilter, "needs_review", "confidence", "notification__source")
    list_select_related = ("notification",)
    autocomplete_fields = ("notification",)
    readonly_fields = ("criteria_hash", "confidence", "needs_review")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("notification")

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        notice_ids = {obj.notification_id}
        if change:
            current = Post.objects.select_for_update().get(pk=obj.pk)
            notice_ids.add(current.notification_id)
            obj.needs_review = current.needs_review
            obj.confidence = current.confidence
        list(Notification.objects.select_for_update().filter(pk__in=notice_ids).order_by("pk"))
        if not change or form.has_changed():
            obj.needs_review = True
            _return_to_review(notice_ids)
        super().save_model(request, obj, form, change)

    @transaction.atomic
    def delete_model(self, request, obj):
        self._delete_posts(Post.objects.filter(pk=obj.pk))

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        self._delete_posts(queryset)

    def _delete_posts(self, queryset):
        notice_ids = set(
            queryset.select_for_update(of=("self",))
            .order_by("pk").values_list("notification_id", flat=True)
        )
        list(Notification.objects.select_for_update().filter(pk__in=notice_ids).order_by("pk"))
        queryset.delete()
        _return_to_review(notice_ids)

    @admin.display(description="Notification", ordering="notification__title")
    def notification_record(self, obj):
        return format_html(
            '<a href="{}">{}</a>',
            reverse("admin:recruitment_notification_change", args=[obj.notification_id]),
            obj.notification.title,
        )


@admin.register(IngestionRun)
class IngestionRunAdmin(RecruitmentPermissions, admin.ModelAdmin):
    list_display = ("source_code", "source", "status", "started_at", "finished_at")
    list_filter = ("source_code", "status")
    search_fields = ("source_code", "source__name")
    date_hierarchy = "started_at"
    list_select_related = ("source",)
    readonly_fields = (
        "source",
        "source_code",
        "status",
        "started_at",
        "finished_at",
        "stats",
        "error_codes",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
