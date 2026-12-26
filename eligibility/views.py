"""Authenticated eligibility evaluation, persisted explanations and previous results."""

import logging

from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import verified_user_required
from accounts.models import Profile
from eligibility.forms import EvaluationForm
from eligibility.models import EligibilityResult
from eligibility.services import evaluate_for_user, evaluation_date, result_is_stale
from recruitment.models import Post

logger = logging.getLogger(__name__)


def _unavailable(request, *, status=404):
    return render(
        request,
        "eligibility/unavailable.html",
        {
            "temporary": status == 503,
            "active_page": "eligibility",
        },
        status=status,
    )


@require_http_methods(["GET", "POST"])
@verified_user_required
def evaluate_post(request, pk):
    post = (
        Post.objects.select_related("notification__source")
        .filter(pk=pk, notification__review_state="approved", notification__is_current=True)
        .exclude(notification__published_on__gt=evaluation_date())
        .first()
    )
    if post is None:
        return _unavailable(request)
    profiles = Profile.objects.filter(user=request.user).order_by("-is_active", "pk")
    first_profile = profiles.first()
    data = (
        request.POST
        if request.method == "POST"
        else (request.GET if "profile" in request.GET else None)
    )
    form = EvaluationForm(data, user=request.user, initial={"profile": first_profile})
    status = 200
    previous = None
    if data is not None:
        if form.is_valid():
            profile = form.cleaned_data["profile"]
            if request.method == "POST":
                try:
                    result = evaluate_for_user(request.user, profile.pk, post.pk)
                except Http404:
                    return _unavailable(request)
                except DatabaseError:
                    logger.error("Eligibility persistence failed")
                    return _unavailable(request, status=503)
                else:
                    return redirect("eligibility:result", pk=result.pk)
            previous = EligibilityResult.objects.filter(profile=profile, post=post).first()
        else:
            status = 400
    elif first_profile:
        previous = EligibilityResult.objects.filter(profile=first_profile, post=post).first()
    return render(
        request,
        "eligibility/evaluate.html",
        {
            "form": form,
            "post": post,
            "has_profiles": first_profile is not None,
            "previous": previous,
            "active_page": "eligibility",
        },
        status=status,
    )


@require_GET
@verified_user_required
def result_detail(request, pk):
    result = (
        EligibilityResult.objects.filter(profile__user=request.user, pk=pk)
        .select_related(
            "profile",
            "post__notification__source",
        )
        .first()
    )
    if result is None:
        return _unavailable(request)
    return render(
        request,
        "eligibility/result.html",
        {
            "result": result,
            "stale": result_is_stale(result),
            "decision_page": Paginator(result.decision_versions.all(), 20).get_page(
                request.GET.get("decision_page")
            ),
            "active_page": "eligibility",
        },
    )


@require_GET
@verified_user_required
def evaluation_history(request):
    results = (
        EligibilityResult.objects.filter(profile__user=request.user)
        .select_related(
            "profile",
            "post__notification__source",
        )
        .order_by("-checked_on", "-pk")
    )
    page = Paginator(results, 20).get_page(request.GET.get("page"))
    for result in page:
        result.stale = result_is_stale(result)
    return render(
        request,
        "eligibility/history.html",
        {
            "page_obj": page,
            "active_page": "eligibility",
        },
    )
