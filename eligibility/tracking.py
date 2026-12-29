"""Candidate-owned application state, separate from eligibility decisions."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import Profile
from eligibility.models import EligibilityResult
from eligibility.services import evaluate_for_user


def require_candidate(user):
    if not user.is_authenticated or not user.is_active or not user.is_verified:
        raise PermissionDenied


@transaction.atomic
def update_tracking(user, result_id, status, *, application_ref=None, application_notes=None):
    require_candidate(user)
    if status not in EligibilityResult.ResultStatus.values:
        raise ValidationError("Choose a supported tracking status.")
    if application_notes is not None and len(application_notes) > 5000:
        raise ValidationError("Application notes must be at most 5000 characters.")
    # Match evaluation's profile-first lock order and recheck ownership under lock.
    profile = get_object_or_404(
        Profile.objects.select_for_update(of=("self",)).filter(
            user=user, eligibility_results__pk=result_id
        )
    )
    result = get_object_or_404(
        EligibilityResult.objects.select_related("post__notification").select_for_update(
            of=("self", "post__notification")
        ).filter(profile=profile),
        pk=result_id,
    )
    if not result.can_manage_tracking:
        raise Http404
    result.result_status = status
    if status == EligibilityResult.ResultStatus.APPLIED:
        if result.applied_on is None:
            result.applied_on = timezone.now()
        if application_ref is not None:
            result.application_ref = application_ref.strip() or None
        if application_notes is not None:
            result.application_notes = application_notes.strip() or None
    result.full_clean()
    result.save(
        update_fields=["result_status", "applied_on", "application_ref", "application_notes"]
    )
    return result


@transaction.atomic
def track_post(user, profile_id, post_id, status, **information):
    require_candidate(user)
    # Evaluator owns the profile lock and unique result creation; rules are unchanged.
    result = evaluate_for_user(user, profile_id, post_id)
    return update_tracking(user, result.pk, status, **information)
