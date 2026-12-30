"""Owned, transactional Django persistence around the framework-independent rules."""

import hashlib
import json
from dataclasses import asdict, fields
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import Profile
from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.models import DecisionVersion, EligibilityResult
from recruitment.models import Notification, Post
from recruitment.deadlines import ist_now


RULE_VERSION = 8
EVIDENCE_FIELDS = (
    "verdict", "reasons", "quoted_clause", "criteria_hash", "checks", "input_hash", "last_verified",
)


def _record_decision(result, *, date=None, rule_version=None):
    evidence = {field: getattr(result, field) for field in EVIDENCE_FIELDS}
    if result.last_verified is not None:
        evidence["last_verified"] = result.last_verified.isoformat()
    return DecisionVersion.objects.create(
        result=result, checked_on=result.checked_on, effective_date=date, rule_version=rule_version,
        evidence=evidence,
    )


def evaluation_date():
    return timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))


def inputs_for(profile, post):
    """Adapt loaded ORM values without lazy queries when notification is joined."""
    candidate = ProfileInput(
        **{field.name: getattr(profile, field.name) for field in fields(ProfileInput)}
    )
    notice = NotificationInput(
        **{
            field.name: getattr(post.notification, field.name)
            for field in fields(NotificationInput)
        }
    )
    vacancy = PostInput(
        notification=notice,
        **{
            field.name: getattr(post, field.name)
            for field in fields(PostInput)
            if field.name != "notification"
        },
    )
    return candidate, vacancy


def input_fingerprint(profile, post, *, today=None, clock=None):
    candidate, vacancy = inputs_for(profile, post)
    today = today if today is not None else evaluation_date()
    payload = {
        "profile": asdict(candidate),
        "post": asdict(vacancy),
        "date": today,
        "expired": post.notification.expired(today, clock),
        "rule_version": RULE_VERSION,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def result_is_stale(result):
    return (
        not result.input_hash
        or not result.checks
        or result.input_hash != input_fingerprint(result.profile, result.post)
        or timezone.now() - result.checked_on >= timedelta(days=3)
    )


@transaction.atomic
def evaluate_for_user(user, profile_id, post_id):
    """Serialize evaluations by owned profile and atomically update the unique pair.

    Locks also prevent profile/criteria edits from changing the snapshot mid-check.
    Application tracking fields remain outside update defaults and are preserved.
    """
    if not user.is_authenticated or not user.is_active or not user.is_verified:
        raise PermissionDenied
    # Ownership is enforced here as well as in the form; never adopt orphan rows.
    profile = get_object_or_404(
        Profile.objects.select_for_update().filter(user=user), pk=profile_id
    )
    post = get_object_or_404(
        Post.objects.select_for_update(of=("self",)).filter(
            notification__review_state="approved", notification__is_current=True
        ),
        pk=post_id,
    )
    post.notification = Notification.objects.select_for_update().get(pk=post.notification_id)
    moment = ist_now()
    today, clock = moment.date(), moment.time()
    if (post.notification.review_state != "approved" or not post.notification.is_current
            or post.notification.awaiting_publication(today)):
        from django.http import Http404

        raise Http404
    candidate, vacancy = inputs_for(profile, post)
    evaluation = Evaluator().evaluate(candidate, vacancy, today=today, clock=clock)
    now = timezone.now()
    prior = EligibilityResult.objects.select_for_update().filter(profile=profile, post=post).first()
    if prior and not prior.decision_versions.exists():
        _record_decision(prior)
    result, _ = EligibilityResult.objects.update_or_create(
        profile=profile,
        post=post,
        defaults={
            "verdict": evaluation.verdict,
            "reasons": "; ".join(evaluation.reasons) if evaluation.reasons else None,
            "quoted_clause": evaluation.quoted_clause,
            "criteria_hash": evaluation.criteria_hash,
            "checks": evaluation.checks_data,
            "input_hash": input_fingerprint(profile, post, today=today, clock=clock),
            "checked_on": now,
            "last_verified": now,
        },
    )
    _record_decision(result, date=today, rule_version=RULE_VERSION)
    return result
