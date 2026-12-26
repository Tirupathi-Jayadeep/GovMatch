"""Transactional publication decisions and their administrative evidence."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from eligibility.models import EligibilityResult
from recruitment.models import Notification, Post, Source
from recruitment.readiness import readiness


@transaction.atomic
def publish_notification(notification_id, *, actor=None, expected_fingerprint=None):
    source_id = Notification.objects.values_list("source_id", flat=True).get(pk=notification_id)
    if source_id is not None and not Source.objects.select_for_update(no_key=True).filter(pk=source_id).first():
        raise ValidationError("The source changed during review. Reload and review it again.")
    posts = list(
        Post.objects.select_for_update().filter(notification_id=notification_id).order_by("pk")
    )
    notification = Notification.objects.select_for_update().get(pk=notification_id)
    if (
        notification.source_id != source_id
        or set(notification.posts.values_list("pk", flat=True)) != {post.pk for post in posts}
    ):
        raise ValidationError("The vacancies changed during review. Reload and review them again.")
    if actor is not None and expected_fingerprint != notification.review_fingerprint(posts):
        raise ValidationError("The notice changed during review. Reload and review it again.")
    blockers = readiness(notification, posts, verify_file=True)["blockers"]
    if blockers:
        raise ValidationError(blockers)
    notification.full_clean()
    for post in posts:
        post.full_clean()
    ancestors = []
    parent_id = notification.supersedes_id
    while parent_id and parent_id not in ancestors:
        ancestors.append(parent_id)
        parent_id = Notification.objects.values_list("supersedes_id", flat=True).get(pk=parent_id)
    older = Notification.objects.filter(pk__in=ancestors, review_state="approved")
    older_ids = list(older.values_list("pk", flat=True))
    older.update(is_current=False)
    EligibilityResult.objects.filter(post__notification_id__in=older_ids).update(input_hash="")
    notification.review_state = "approved"
    notification.is_current = True
    notification.last_verified = timezone.now()
    notification.save(update_fields=["review_state", "is_current", "last_verified"])
    if actor is not None:
        log_review(actor, notification, "approve", expected_fingerprint)
    return notification


@transaction.atomic
def reject_notification(notification_id, *, actor, expected_fingerprint):
    posts = list(
        Post.objects.select_for_update().filter(notification_id=notification_id).order_by("pk")
    )
    notification = Notification.objects.select_for_update().get(pk=notification_id)
    if (
        set(notification.posts.values_list("pk", flat=True)) != {post.pk for post in posts}
        or expected_fingerprint != notification.review_fingerprint(posts)
    ):
        raise ValidationError("The notice changed during review. Reload and review it again.")
    notification.review_state = "rejected"
    notification.save(update_fields=["review_state"])
    EligibilityResult.objects.filter(post__notification=notification).update(input_hash="")
    log_review(actor, notification, "reject", expected_fingerprint)


def log_review(actor, notification, decision, fingerprint):
    from django.contrib.admin.models import CHANGE, LogEntry
    from django.contrib.contenttypes.models import ContentType

    LogEntry.objects.log_action(
        user_id=actor.pk,
        content_type_id=ContentType.objects.get_for_model(Notification).pk,
        object_id=notification.pk,
        object_repr=str(notification),
        action_flag=CHANGE,
        change_message=f"Ingestion review: {decision}. Evidence SHA-256 {fingerprint}.",
    )
