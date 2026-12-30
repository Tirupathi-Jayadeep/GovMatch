"""Owned, idempotent alert generation and an explicitly processed email outbox."""

import hashlib
import json
import logging
import uuid
from dataclasses import asdict, fields
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.utils.crypto import salted_hmac
from django.utils import timezone

from accounts.models import Profile
from eligibility.evaluator import NotificationInput, PostInput, ProfileInput
from eligibility.models import EligibilityResult
from eligibility.services import evaluate_for_user, evaluation_date, result_is_stale
from notifications.models import Alert, MatchCheckpoint
from recruitment.models import Notification, Post
from recruitment.scope import recommendation_filter
from recruitment.preparation import current_resources

logger = logging.getLogger(__name__)
WINDOWS = {"1d": 1, "3d": 3, "7d": 7}


def record_version(post):
    notice = NotificationInput(
        **{f.name: getattr(post.notification, f.name) for f in fields(NotificationInput)}
    )
    vacancy = PostInput(
        notification=notice,
        **{f.name: getattr(post, f.name) for f in fields(PostInput) if f.name != "notification"},
    )
    values = {
        "post": asdict(vacancy),
        "title": post.notification.title,
        "content": post.notification.content_hash,
        "name": post.post_name,
        "official_url": post.notification.url,
        "application_url": post.notification.apply_url,
        "source": post.notification.source_id,
        "published": post.notification.published_on,
    }
    # A schema upgrade by itself must not generate a recruitment update.
    if not vacancy.pathways:
        values["post"].pop("pathways")
    if not notice.closing_time:
        values["post"]["notification"].pop("closing_time")
    return hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()


def preference_allows(user, kind):
    if not user.is_active or not user.is_verified:
        return False
    if kind == Alert.AlertType.DEADLINE_REMINDER:
        return user.notification_pref_deadlines in WINDOWS
    if kind in (Alert.AlertType.CORRIGENDUM, Alert.AlertType.PREPARATION):
        return user.notification_pref_profile_updates
    return user.notification_pref_new_jobs and (
        kind != Alert.AlertType.NEW_CHECK or user.notification_pref_profile_updates
    )


def emit_alert(user, kind, notice, post, identity, message, *, deadline=None):
    if user is None or user.pk is None:
        raise PermissionDenied("An alert requires a candidate owner.")
    if not preference_allows(user, kind):
        return None, False
    key = hashlib.sha256(
        f"{user.pk}:{kind}:{notice.pk}:{post.pk if post else ''}:{identity}".encode()
    ).hexdigest()
    return Alert.objects.get_or_create(
        event_key=key,
        defaults={
            "user": user,
            "type": kind,
            "notification": notice,
            "post": post,
            "message": message[:500],
            "deadline_on": deadline,
            "email_state": Alert.EmailState.PENDING
            if user.notification_pref_email and kind != Alert.AlertType.PREPARATION
            else Alert.EmailState.SUPPRESSED,
        },
    )


def process_preparation_alerts(*, user_id=None):
    """One in-app update per applicant and reviewed resource, even after closing."""
    applicants = EligibilityResult.objects.filter(
        result_status="applied", profile__user__is_active=True,
        profile__user__is_verified=True, profile__user__notification_pref_profile_updates=True,
    )
    if user_id is not None:
        applicants = applicants.filter(profile__user_id=user_id)
    posts = Post.objects.filter(
        pk__in=applicants.values("post_id"), resources__verified_at__isnull=False,
        notification__is_current=True, notification__review_state="approved",
    ).distinct().select_related("notification").prefetch_related("resources", "notification__posts")
    stats = {"created": 0, "resources": 0}
    for post in posts.iterator(chunk_size=100):
        materials = current_resources(post)
        if not materials:
            continue
        stats["resources"] += len(materials)
        owners = applicants.filter(post=post).select_related("profile__user").order_by(
            "profile__user_id", "pk"
        )
        previous = None
        for result in owners.iterator(chunk_size=100):
            user = result.profile.user
            if user.pk == previous:
                continue
            previous = user.pk
            for item in materials:
                _, created = emit_alert(
                    user, Alert.AlertType.PREPARATION, post.notification, post, item.resource_version,
                    f"{item.get_kind_display()} for {post.post_name} · {item.title}. "
                    "Open tracking to see current official materials.",
                )
                stats["created"] += created
    return stats


def _deadline_identity(notice):
    return notice.last_date.isoformat() + (
        "T" + notice.closing_time.isoformat() if notice.closing_time else ""
    )


def _revision_identity(notice):
    # A revision may change several posts at once. A candidate following the
    # parent gets one notice-level update for this entire set of reviewed facts.
    # Include portal and post edits even if the issuer reused the same PDF.
    post_fields = [f.name for f in fields(PostInput) if f.name != "notification"]
    identity = {
        "parent": notice.supersedes_id,
        "content": notice.content_hash,
        "source": notice.source_id,
        "title": notice.title,
        "url": notice.url,
        "apply_url": notice.apply_url,
        "published": notice.published_on,
        "notice": {f.name: getattr(notice, f.name) for f in fields(NotificationInput)},
        "posts": list(notice.posts.order_by("pk").values("pk", "post_name", *post_fields)),
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True, default=str).encode()).hexdigest()


def _open_notice(notice, today):
    return (
        notice.review_state == "approved"
        and notice.is_current
        and not notice.awaiting_publication(today)
        and (notice.status not in ("cancelled", "error"))
        and not notice.expired(today)
    )


def process_reminders(*, today=None, user_id=None):
    today = today if today is not None else evaluation_date()
    stats = {"examined": 0, "created": 0}
    candidates = (
        EligibilityResult.objects.filter(
            result_status__in=["saved", "applied"],
            profile__user__is_active=True,
            profile__user__is_verified=True,
            post__notification__last_date__gte=today,
            post__notification__last_date__lte=today + timedelta(days=7),
            post__notification__review_state="approved",
            post__notification__is_current=True,
        )
        .exclude(post__notification__status__in=["cancelled", "error"])
        .select_related("profile__user")
    )
    if user_id is not None:
        candidates = candidates.filter(profile__user_id=user_id)
    for result in candidates.iterator(chunk_size=200):
        stats["examined"] += 1
        with transaction.atomic():
            profile = (
                Profile.objects.select_for_update(of=("self",))
                .select_related("user")
                .filter(pk=result.profile_id, user__is_active=True, user__is_verified=True)
                .first()
            )
            if profile is None or (user_id is not None and profile.user_id != user_id):
                continue
            # Same profile -> post -> notification lock order as evaluation services.
            post = Post.objects.select_for_update().filter(pk=result.post_id).first()
            if (
                post is None
                or not EligibilityResult.objects.filter(
                    pk=result.pk, profile=profile, result_status__in=["saved", "applied"]
                ).exists()
            ):
                continue
            notice = Notification.objects.select_for_update().get(pk=post.notification_id)
            user = profile.user
            window = WINDOWS.get(user.notification_pref_deadlines)
            if not window or not _open_notice(notice, today) or notice.last_date is None:
                continue
            if not 0 <= (notice.last_date - today).days <= window:
                continue
            _, created = emit_alert(
                user,
                Alert.AlertType.DEADLINE_REMINDER,
                notice,
                post,
                _deadline_identity(notice),
                f"Deadline reminder: {post.post_name} closes on {notice.deadline_label}.",
                deadline=notice.last_date,
            )
            stats["created"] += created
    return stats


def _ancestor_users(notice):
    ancestors, parent = [], notice.supersedes_id
    while parent and parent not in ancestors:
        ancestors.append(parent)
        parent = (
            Notification.objects.filter(pk=parent).values_list("supersedes_id", flat=True).first()
        )
    return set(
        EligibilityResult.objects.filter(
            post__notification_id__in=ancestors, profile__user__isnull=False
        ).values_list("profile__user_id", flat=True)
    )


def _update_message(notice, post=None):
    # Keep actionable facts ahead of long titles (messages are capped at 500).
    subject = f"{post.post_name} - {notice.title}" if post else notice.title
    if notice.status == Notification.Status.CANCELLED:
        return f"Recruitment cancelled. Check the official cancellation notice for {subject}."
    if notice.status == Notification.Status.ERROR:
        return f"Recruitment details need verification. Check the official notice for {subject}."
    deadline = (
        f"Recorded deadline: {notice.deadline_label}."
        if notice.last_date
        else "Deadline unconfirmed."
    )
    return f"Recruitment updated. {deadline} Review the official criteria for {subject}."


@transaction.atomic
def _process_candidate_post(profile_id, post_id, today, ancestor_cache, user_id=None):
    profile = (
        Profile.objects.select_for_update(of=("self",))
        .select_related("user")
        .filter(pk=profile_id, user__is_active=True, user__is_verified=True)
        .first()
    )
    if profile is None or (user_id is not None and profile.user_id != user_id):
        return {"evaluated": 0, "created": 0}
    post = Post.objects.select_for_update().filter(pk=post_id).first()
    if post is None:
        return {"evaluated": 0, "created": 0}
    notice = Notification.objects.select_for_update().get(pk=post.notification_id)
    post.notification = notice
    stats = {"evaluated": 0, "created": 0}
    if notice.review_state != "approved" or not notice.is_current or notice.awaiting_publication(today):
        return stats
    cache_key = (notice.pk, notice.supersedes_id)
    if cache_key not in ancestor_cache:
        ancestor_cache[cache_key] = _ancestor_users(notice)
    user = profile.user
    old = (
        EligibilityResult.objects.filter(profile=profile, post=post)
        .select_related("profile", "post__notification")
        .first()
    )
    version = record_version(post)
    related_revision = user.pk in ancestor_cache[cache_key]
    if related_revision:
        # Each approved version has one shared snapshot. Avoid reading every
        # sibling post again for each profile/post pair. Delivery recomputes
        # the snapshot independently before claiming any queued message.
        version_key = (*cache_key, notice.last_verified)
        if version_key not in ancestor_cache:
            ancestor_cache[version_key] = _revision_identity(notice)
        _, created = emit_alert(
            user,
            Alert.AlertType.CORRIGENDUM,
            notice,
            None,
            ancestor_cache[version_key],
            _update_message(notice),
        )
        stats["created"] += created
    if old is None and not _open_notice(notice, today):
        return stats
    result = old
    if old is None or result_is_stale(old):
        result = evaluate_for_user(user, profile.pk, post.pk)
        stats["evaluated"] += 1
    # A candidate can save/apply before the first scheduled alert sweep. The
    # original evaluation already captured the deadline, status and criteria.
    changed = False
    if old is not None:
        if old.notification_seen_hash:
            changed = old.notification_seen_hash != version
        elif old.result_status in ("saved", "applied") and not related_revision:
            # A manual recheck may already have replaced the mutable result.
            baseline = (
                old.decision_versions.order_by("pk")
                .values_list("evidence__criteria_hash", flat=True).first()
                or old.criteria_hash
            )
            changed = bool(baseline and baseline != result.criteria_hash)
    if changed and not related_revision:
        _, created = emit_alert(
            user,
            Alert.AlertType.CORRIGENDUM,
            notice,
            post,
            version,
            _update_message(notice, post),
        )
        stats["created"] += created
    elif (
        (old is None or not old.notification_seen_hash or old.verdict != result.verdict)
        and not related_revision
        and _open_notice(notice, today)
        and result.verdict in ("eligible", "check")
    ):
        kind = (
            Alert.AlertType.NEW_ELIGIBLE
            if result.verdict == "eligible"
            else Alert.AlertType.NEW_CHECK
        )
        _, created = emit_alert(
            user,
            kind,
            notice,
            post,
            version,
            f"{result.get_verdict_display()}: {post.post_name} - {notice.title}. Review the recorded evaluation before applying.",
        )
        stats["created"] += created
    EligibilityResult.objects.filter(pk=result.pk).update(notification_seen_hash=version)
    return stats


def _profile_version(profile):
    values = [getattr(profile, f.name) for f in fields(ProfileInput)]
    user = profile.user
    values.extend([user.pk, user.notification_pref_new_jobs, user.notification_pref_profile_updates,
                   user.notification_pref_email])
    return salted_hmac("govmatch.match", json.dumps(values, sort_keys=True, default=str),
                       algorithm="sha256").hexdigest()


def process_recruitment_alerts(*, user_id=None, pair_limit=None, after=None, incremental=False):
    """Explicit match/update processing; never invoked by a dashboard GET or ingestion."""
    stats = {"evaluated": 0, "created": 0}
    today, ancestor_cache = evaluation_date(), {}
    if incremental and (user_id is not None or pair_limit is not None or after is not None):
        raise ValueError("Only complete scheduled sweeps may advance the checkpoint")
    posts = (
        Post.objects.filter(notification__review_state="approved", notification__is_current=True)
        .filter(recommendation_filter())
        .exclude(notification__published_on__gt=today)
        .order_by("pk")
    )
    profiles = (
        Profile.objects.filter(user__is_active=True, user__is_verified=True)
        .order_by("pk")
    )
    if user_id is not None:
        profiles = profiles.filter(user_id=user_id)
    if after is not None:
        profiles = profiles.filter(pk__gte=after[0])
    if pair_limit is not None:
        stats["pairs_processed"] = 0
        stats["resume_after"] = None
    if incremental:
        from eligibility.services import RULE_VERSION

        previous = MatchCheckpoint.objects.filter(pk=1, day=today).first()
        current = MatchCheckpoint(pk=1, day=today)
        post_ids, changed = [], []
        for post in posts.select_related("notification").defer("notification__raw_text").iterator():
            notice = post.notification
            try:
                version = [record_version(post), notice.supersedes_id, notice.expired(today), RULE_VERSION]
            except Exception as exc:
                logger.error("Post version failed post=%s error=%s", post.pk, type(exc).__name__)
                stats["errors"] = stats.get("errors", 0) + 1
                continue
            current.posts[str(post.pk)] = version
            post_ids.append(post.pk)
            if not previous or previous.posts.get(str(post.pk)) != version:
                changed.append(post.pk)
        profiles = profiles.select_related("user")
    else:
        post_ids = list(posts.values_list("pk", flat=True))
        profiles = profiles.values_list("pk", flat=True)
    for profile in profiles.iterator(chunk_size=100):
        profile_id = profile.pk if incremental else profile
        selected = post_ids
        if incremental:
            try:
                version = _profile_version(profile)
            except Exception as exc:
                logger.error("Profile version failed profile=%s error=%s", profile_id, type(exc).__name__)
                stats["errors"] = stats.get("errors", 0) + 1
                continue
            current.profiles[str(profile_id)] = version
            if previous and previous.profiles.get(str(profile_id)) == version:
                selected = changed
        for post_id in selected:
            if after is not None and (profile_id, post_id) <= tuple(after):
                continue
            try:
                outcome = _process_candidate_post(profile_id, post_id, today, ancestor_cache, user_id)
            except Exception as exc:
                logger.error("Match failed profile=%s post=%s error=%s", profile_id, post_id, type(exc).__name__)
                stats["errors"] = stats.get("errors", 0) + 1
                ancestor_cache.clear()
            else:
                for key in ("evaluated", "created"):
                    stats[key] += outcome[key]
            if pair_limit is not None:
                stats["pairs_processed"] += 1
                if stats["pairs_processed"] >= pair_limit:
                    stats["resume_after"] = [profile_id, post_id]
                    return stats
    if incremental and not stats.get("errors"):
        current.save()
    return stats


def _email_allowed(alert):
    if alert.type == Alert.AlertType.PREPARATION:
        return False
    user, notice = alert.user, alert.notification
    if (
        alert.dismissed
        or not user.notification_pref_email
        or not preference_allows(user, alert.type)
    ):
        return False
    if (notice is None or notice.review_state != "approved" or not notice.is_current
            or notice.awaiting_publication()):
        return False
    if alert.post_id and alert.post.notification_id != notice.pk:
        return False
    if alert.type in (Alert.AlertType.NEW_ELIGIBLE, Alert.AlertType.NEW_CHECK) and not (
        Notification.objects.filter(recommendation_filter(prefix=""), pk=notice.pk).exists()
    ):
        return False
    if alert.event_key:
        if alert.type == Alert.AlertType.DEADLINE_REMINDER:
            if not notice.last_date:
                return False
            identity = _deadline_identity(notice)
        elif alert.post_id:
            identity = record_version(alert.post)
        elif alert.type == Alert.AlertType.CORRIGENDUM:
            if user.pk not in _ancestor_users(notice):
                return False
            identity = _revision_identity(notice)
        else:
            return False
        current_key = hashlib.sha256(
            f"{user.pk}:{alert.type}:{notice.pk}:{alert.post_id or ''}:{identity}".encode()
        ).hexdigest()
        if current_key != alert.event_key:
            return False
    today = evaluation_date()
    if alert.type == Alert.AlertType.CORRIGENDUM:
        return True
    if not _open_notice(notice, today):
        return False
    if alert.type == Alert.AlertType.DEADLINE_REMINDER:
        return (
            alert.deadline_on == notice.last_date
            and notice.last_date is not None
            and (
                0
                <= (notice.last_date - today).days
                <= WINDOWS.get(user.notification_pref_deadlines, -1)
            )
            and EligibilityResult.objects.filter(
                profile__user=user, post_id=alert.post_id, result_status__in=["saved", "applied"]
            ).exists()
        )
    if alert.event_key and alert.type in (Alert.AlertType.NEW_ELIGIBLE, Alert.AlertType.NEW_CHECK):
        expected_verdict = "eligible" if alert.type == Alert.AlertType.NEW_ELIGIBLE else "check"
        candidates = EligibilityResult.objects.filter(
            profile__user=user, post_id=alert.post_id, verdict=expected_verdict,
        ).select_related("profile")
        for result in candidates:
            result.post = alert.post
            if not result_is_stale(result):
                return True
        return False
    return True


def deliver_pending_alerts(*, limit=500, user_id=None, versioned_only=False):
    """Only explicit temporary SMTP rejections may re-enter the pending queue."""
    from accounts.email import TemporaryRejection, send_alert_email

    stats = {"sent": 0, "failed": 0, "suppressed": 0}
    pending = Alert.objects.filter(Q(retry_after=None) | Q(retry_after__lte=timezone.now()),
                                   email_state=Alert.EmailState.PENDING)
    if versioned_only:
        pending = pending.exclude(event_key__isnull=True).exclude(event_key="")
    if user_id is not None:
        pending = pending.filter(user_id=user_id)
    for _ in range(limit):
        with transaction.atomic():
            alert = (
                pending.select_for_update(of=("self",), skip_locked=True)
                .select_related("user", "notification", "post__notification")
                .order_by("pk")
                .first()
            )
            if alert is None:
                break
            if not _email_allowed(alert):
                alert.email_state = Alert.EmailState.SUPPRESSED
                alert.save(update_fields=["email_state"])
                stats["suppressed"] += 1
                continue
            alert.email_state = Alert.EmailState.SENDING
            alert.email_attempted_at = timezone.now()
            alert.email_claim = uuid.uuid4()
            alert.save(update_fields=["email_state", "email_attempted_at", "email_claim"])
        try:
            sent = send_alert_email(
                alert.user.email, alert.message, alert.notification.official_link
            )
        except TemporaryRejection:
            if alert.retry_count < 2:
                updated = Alert.objects.filter(
                    pk=alert.pk, email_state=Alert.EmailState.SENDING, email_claim=alert.email_claim
                ).update(email_state=Alert.EmailState.PENDING, retry_count=alert.retry_count + 1,
                         retry_after=timezone.now() + timedelta(hours=1 if not alert.retry_count else 4),
                         email_claim=None)
                if updated:
                    stats["deferred"] = stats.get("deferred", 0) + 1
                else:
                    stats["failed"] += 1
                continue
            sent = False
        except Exception:
            logger.error("Recruitment alert delivery failed")
            sent = False
        completed = Alert.objects.filter(
            pk=alert.pk, email_state=Alert.EmailState.SENDING, email_claim=alert.email_claim
        ).update(
            email_state=Alert.EmailState.SENT if sent else Alert.EmailState.FAILED,
            email_sent_at=timezone.now() if sent else None,
        )
        if completed:
            stats["sent" if sent else "failed"] += 1
        else:
            logger.error("Alert delivery claim changed; operator review required")
    return stats
