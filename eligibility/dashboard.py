"""Read-only candidate dashboards and explicit owned tracking/recheck actions."""

from dataclasses import fields
from datetime import timedelta
from itertools import groupby
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import verified_user_required
from accounts.models import Profile
from recruitment.scope import recommendation_filter
from eligibility.classification import (
    classify_education,
    classify_job_type,
    classify_location,
    classify_sector,
)
from eligibility.models import EligibilityResult
from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.forms import DiscoveryForm, EvaluationForm
from eligibility.services import inputs_for
from eligibility.services import evaluate_for_user, evaluation_date, result_is_stale
from eligibility.tracking import require_candidate, track_post, update_tracking
from eligibility.tracking_forms import (
    DashboardFilterForm,
    RecheckForm,
    StartTrackingForm,
    TrackingForm,
)
from notifications.models import Alert
from recruitment.preparation_plans import role_details, selection_plan
from recruitment.models import Post, PreparationResource, Source
from recruitment.preparation import current_resources
from recruitment.deadlines import expired_filter, ist_now


@require_GET
@verified_user_required
def discover(request):
    """Preview current matches without modifying decisions or application history."""
    require_candidate(request.user)
    params = request.GET.copy()
    if "profile" not in params and any(k in params for k in DiscoveryForm.base_fields.keys() | {"category"}):
        default = DiscoveryForm(user=request.user).fields["profile"].queryset.first()
        if default:
            params["profile"] = default.pk
    form = DiscoveryForm(params if "profile" in params else None, user=request.user)
    profiles = form.fields["profile"].queryset
    if form.is_bound:
        if not form.is_valid():
            return render(request, "eligibility/action_error.html", {"form": form}, status=400)
        profile = form.cleaned_data["profile"]
    else:
        profile = profiles.first()
        form.initial["profile"] = profile
    filters = form.cleaned_data if form.is_bound else {}
    service_only = filters.get("service_only", False)
    category = filters.get("category", "")
    verdict_filter = filters.get("verdict", "")
    sort = filters.get("sort", "")
    now = ist_now()
    today = now.date()
    groups = {"eligible": [], "check": [], "not_eligible": []}
    ordered = []
    if profile:
        evaluator = Evaluator()
        candidate = ProfileInput(**{f.name: getattr(profile, f.name) for f in fields(ProfileInput)})
        visible = (
            Post.objects.filter(notification__review_state="approved", notification__is_current=True)
            .filter(recommendation_filter(category))
            .exclude(notification__status__in=["cancelled", "error"])
            .exclude(expired_filter(today, prefix="notification__", clock=now.time()))
            .exclude(notification__published_on__gt=today)
        )
        for word in filters.get("q", "").split():
            visible = visible.filter(
                Q(post_name__icontains=word) | Q(notification__title__icontains=word)
                | Q(notification__source__name__icontains=word) | Q(required_degree__icontains=word)
                | Q(required_branch__icontains=word)
            )
        deadline = filters.get("deadline")
        if deadline == "unknown":
            visible = visible.filter(notification__last_date__isnull=True)
        elif deadline:
            visible = visible.filter(notification__last_date__lte=today + timedelta(days=int(deadline)))
        records = EligibilityResult.objects.filter(profile=profile)
        tracking = filters.get("tracking")
        if tracking == "new":
            visible = visible.exclude(pk__in=records.exclude(result_status="pending").values("post_id"))
        elif tracking:
            visible = visible.filter(pk__in=records.filter(result_status=tracking).values("post_id"))
        # The first pass needs criteria only. Do not retain thousands of explanations
        # or load PDF text before we know which 15 posts will actually be displayed.
        notice_keys = [f.name for f in fields(NotificationInput) if f.name != "raw_text"]
        post_keys = [f.name for f in fields(PostInput) if f.name != "notification"]
        ordering = [F("notification__last_date").asc(nulls_last=True)]
        if sort == "newest":
            ordering.insert(0, F("notification__published_on").desc(nulls_last=True))
        elif sort == "deadline":
            ordering.append(F("notification__closing_time").asc(nulls_last=True))
        query = visible.order_by(*ordering, "notification_id", "pk").values(
            "pk", "notification_id", *post_keys, *("notification__" + k for k in notice_keys))
        previous_id = None
        for item in query.iterator(chunk_size=100):
            if previous_id != item["notification_id"]:
                previous_id = item["notification_id"]
                notice = NotificationInput(**{k: item["notification__" + k] for k in notice_keys})
            vacancy = PostInput(notification=notice, **{k: item[k] for k in post_keys})
            verdict, _, checks = evaluator.screen(candidate, vacancy, today=today, clock=now.time())
            if service_only and not any(c.service_met is True for c in checks):
                continue
            groups[verdict].append(item["pk"])
            if sort:
                ordered.append(item["pk"])
    matches = groups[verdict_filter] if verdict_filter else (
        ordered if sort else [pk for group in groups.values() for pk in group])
    page = Paginator(matches, 15).get_page(
        request.GET.get("page")
    )
    rows = []
    if page.object_list:
        # Recheck visibility and criteria while hydrating the selected page. The
        # prefetch shares each long document between all of its displayed posts.
        selected = {p.pk: p for p in visible.filter(pk__in=page.object_list)
                    .prefetch_related("notification")}
        tracked = {r.post_id: r for r in records.filter(post_id__in=selected).only("post_id", "result_status")}
        for pk in page.object_list:
            if pk not in selected:
                continue
            post = selected[pk]
            source = post.notification
            decision = evaluator.evaluate(*inputs_for(profile, post), today=today, clock=now.time())
            covered = [c.criterion for c in decision.checks if c.service_met is True]
            if (service_only and not covered) or (verdict_filter and decision.verdict != verdict_filter):
                continue
            rows.append({
                "pk": pk, "name": post.post_name, "title": source.title,
                "deadline": source.deadline_label, "source": source.official_link,
                "apply": source.application_link,
                "has_routes": bool(post.pathways),
                "decision": decision, "covered": covered,
                "record": tracked.get(pk), "notice": source, "vacancies": post.vacancies,
                "attention": [c for c in decision.checks if c.passed is not True],
                "role_details": role_details(post),
            })
    page.object_list = rows
    query = {k: v for k, v in filters.items() if v and k not in ("profile", "service_only")}
    if profile:
        query["profile"] = profile.pk
    if service_only:
        query["service_only"] = "on"
    tabs = [(label, len(groups[key]) if key else sum(map(len, groups.values())),
             urlencode({**query, "verdict": key}), key == verdict_filter)
            for key, label in form.fields["verdict"].choices]
    return render(request, "eligibility/discover.html", {
        "form": form, "profile": profile, "today": today, "active_page": "discover",
        "tabs": tabs, "filtered": bool(query.keys() - {"profile"}),
        "counts": {key: len(value) for key, value in groups.items()},
        "page_obj": page,
        "service_only": service_only,
        "querystring": urlencode(query),
    })

SORTS = {
    "deadline_asc": F("post__notification__last_date").asc(nulls_last=True),
    "deadline_desc": F("post__notification__last_date").desc(nulls_last=True),
    "post_name": "post__post_name",
    "verdict": "verdict",
    "applied_desc": F("applied_on").desc(nulls_last=True),
    "recent": "-checked_on",
}


def _joined_results(user, profile):
    return EligibilityResult.objects.filter(
        profile__user=user, profile=profile, post__notification__review_state="approved"
    ).exclude(post__notification__published_on__gt=evaluation_date()).select_related(
        "profile", "post__notification__source"
    )


def _filter_results(query, data, today):
    for key, lookup in (
        ("verdict_filter", "verdict"),
        ("status_filter", "result_status"),
        ("source_filter", "post__notification__source_id"),
    ):
        value = data.get(key)
        if key == "source_filter" and value:
            value = value.pk
        if value and value != "all":
            query = query.filter(**{lookup: value})
    if data.get("search"):
        term = data["search"]
        query = query.filter(
            Q(post__post_name__icontains=term)
            | Q(post__notification__title__icontains=term)
            | Q(post__notification__source__name__icontains=term)
            | Q(post__description__icontains=term)
            | Q(post__required_degree__icontains=term)
            | Q(post__state_restriction__icontains=term)
            | Q(application_ref__icontains=term)
            | Q(application_notes__icontains=term)
        )
    deadline = data.get("deadline_filter")
    if deadline in ("closing_soon", "this_month"):
        query = query.filter(
            post__notification__last_date__range=(
                today,
                today + timedelta(days=7 if deadline == "closing_soon" else 30),
            )
        )
    elif deadline == "expired":
        query = query.filter(expired_filter(today, "post__notification__"))
    elif deadline == "unknown":
        query = query.filter(post__notification__last_date__isnull=True)
    if deadline in ("active", "closing_soon", "this_month"):
        query = (
            query.filter(
                post__notification__review_state="approved", post__notification__is_current=True
            )
            .exclude(post__notification__status__in=["cancelled", "error"])
            .exclude(expired_filter(today, "post__notification__"))
            .filter(
                Q(post__notification__last_date__gte=today)
                | Q(post__notification__last_date__isnull=True)
            )
        )
    elif deadline == "closed":
        query = query.filter(
            Q(post__notification__status__in=["cancelled", "error"])
            | Q(post__notification__is_current=False)
            | ~Q(post__notification__review_state="approved")
        )
    query = query.order_by(SORTS.get(data.get("sort_by"), SORTS["deadline_asc"]), "pk")
    if not any(
        data.get(key + "_filter") not in (None, "", "all")
        for key in ("education", "sector", "job_type", "location")
    ):
        return query
    rows = []
    for result in query.iterator(chunk_size=200):
        post, notice = result.post, result.post.notification
        categories = {
            "education": classify_education(post),
            "sector": classify_sector(notice.source.name if notice.source else "", notice.title),
            "job_type": classify_job_type(post),
            "location": classify_location(post),
        }
        aliases = {
            "ug": "undergraduate (ug)",
            "pg": "postgraduate (pg)",
            "10th": "10th pass",
            "12th": "12th pass",
            "banking": "banking & finance",
            "ssc": "staff selection (ssc)",
            "state_psc": "state psc",
            "upsc": "civil services (upsc)",
            "railway": "railways",
        }
        if any(
            data.get(key + "_filter")
            and data[key + "_filter"].lower() != "all"
            and aliases.get(data[key + "_filter"].lower(), data[key + "_filter"].lower())
            not in value.lower()
            for key, value in categories.items()
        ):
            continue
        result.categories = categories
        rows.append(result)
    return rows


@require_GET
@verified_user_required
def dashboard(request, collection="dashboard"):
    require_candidate(request.user)
    profiles = list(Profile.objects.filter(user=request.user).order_by("-is_active", "pk"))
    submitted = request.GET.copy()
    submitted.setdefault("verdict_filter", "eligible" if collection == "dashboard" else "all")
    form = DashboardFilterForm(
        submitted if request.GET else None,
        user=request.user,
        initial={
            "profile": profiles[0] if profiles else None,
            "verdict_filter": "eligible" if collection == "dashboard" else "all",
            "sort_by": "deadline_asc",
            "group_by": "none",
            "status_filter": collection if collection != "dashboard" else "all",
        },
    )
    if collection != "dashboard":
        form.fields["status_filter"].disabled = True
    valid = not form.is_bound or form.is_valid()
    data = form.cleaned_data if form.is_bound and valid else {}
    profile = data.get("profile") or (profiles[0] if profiles else None)
    base = _joined_results(request.user, profile) if valid else EligibilityResult.objects.none()
    alerts = Alert.objects.filter(user=request.user).filter(
        Q(notification__isnull=True) | Q(notification__review_state="approved"),
        Q(post__isnull=True) | Q(post__notification__review_state="approved"),
    )
    today = evaluation_date()
    available = Q(
        post__notification__review_state="approved", post__notification__is_current=True
    ) & ~Q(post__notification__status__in=["cancelled", "error"]) & ~expired_filter(
        today, "post__notification__"
    )
    counts = base.aggregate(
        total=Count("pk"),
        eligible=Count("pk", filter=Q(verdict="eligible")),
        not_eligible=Count("pk", filter=Q(verdict="not_eligible")),
        check=Count("pk", filter=Q(verdict="check")),
        saved=Count("pk", filter=Q(result_status="saved")),
        applied=Count("pk", filter=Q(result_status="applied")),
        closing_soon=Count(
            "pk",
            filter=available
            & Q(post__notification__last_date__range=(today, today + timedelta(days=7))),
        ),
    )
    if collection != "dashboard":
        data["status_filter"] = collection
        data.setdefault("verdict_filter", "all")
    else:
        data.setdefault("verdict_filter", "eligible")
    rows = _filter_results(base, data, today) if valid else []
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    for result in page:
        if not hasattr(result, "categories"):
            post, notice = result.post, result.post.notification
            result.categories = {
                "education": classify_education(post),
                "sector": classify_sector(
                    notice.source.name if notice.source else "", notice.title
                ),
                "job_type": classify_job_type(post),
                "location": classify_location(post),
            }
        result.stale = result_is_stale(result)
    grouped = []
    group = data.get("group_by")
    if group in ("education", "sector"):
        for title, items in groupby(
            sorted(page.object_list, key=lambda r: r.categories[group]),
            key=lambda r: r.categories[group],
        ):
            grouped.append((title, list(items)))
    params = request.GET.copy()
    params.pop("page", None)
    return render(
        request,
        "eligibility/dashboard.html",
        {
            "form": form,
            "profile": profile,
            "profiles": profiles,
            "page_obj": page,
            "counts": counts,
            "grouped": grouped,
            "collection": collection,
            "active_page": collection,
            "today": today,
            "querystring": params.urlencode(),
            "sources": Source.objects.filter(
                notifications__posts__eligibility_results__profile=profile,
                notifications__review_state="approved",
            ).distinct(),
            "recent_alerts": alerts.filter(dismissed=False).select_related("notification")[:5],
            "unread_count": alerts.filter(dismissed=False, read_at__isnull=True).count(),
            "recent_results": base.order_by("-checked_on", "-pk")[:5],
            "upcoming": base.filter(
                available, post__notification__last_date__range=(today, today + timedelta(days=7))
            ).order_by("post__notification__last_date", "pk")[:5],
        },
        status=200 if valid else 400,
    )


@require_http_methods(["GET", "POST"])
@verified_user_required
def tracking_detail(request, pk):
    require_candidate(request.user)
    result = get_object_or_404(
        EligibilityResult.objects.filter(profile__user=request.user).select_related(
            "profile", "post__notification__source"
        ),
        pk=pk,
    )
    if not result.can_manage_tracking:
        raise Http404
    form = TrackingForm(
        request.POST if request.method == "POST" else None,
        initial={
            "status": result.result_status,
            "application_ref": result.application_ref,
            "application_notes": result.application_notes,
        },
    )
    if request.method == "POST" and form.is_valid():
        try:
            update_tracking(request.user, result.pk, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(
                request, "Tracking information saved. Original application date is preserved."
            )
            return redirect("eligibility:tracking", pk=pk)
    resources = current_resources(result.post) if result.result_status == "applied" and result.notice_available else []
    return render(
        request,
        "eligibility/tracking.html",
        {"form": form, "result": result, "post": result.post, "active_page": "applied",
         "resources": resources,
         "selection": selection_plan(result.post, resources) if resources else None,
         "missing_materials": [label for kind, label in PreparationResource.Kind.choices
                               if not any(item.kind == kind for item in resources)]},
        status=400 if form.errors else 200,
    )


@require_http_methods(["GET", "POST"])
@verified_user_required
def start_tracking(request, pk):
    require_candidate(request.user)
    post = get_object_or_404(
        Post.objects.select_related("notification__source").filter(
            notification__review_state="approved", notification__is_current=True
        ).exclude(notification__published_on__gt=evaluation_date()),
        pk=pk,
    )
    profile = Profile.objects.filter(user=request.user).order_by("-is_active", "pk").first()
    if "profile" in request.GET and request.method == "GET":
        selection = EvaluationForm(request.GET, user=request.user)
        if not selection.is_valid():
            raise Http404
        profile = selection.cleaned_data["profile"]
        record = EligibilityResult.objects.filter(profile=profile, post=post).first()
        if record:
            return redirect("eligibility:tracking", pk=record.pk)
    status = request.GET.get("status", "saved")
    form = StartTrackingForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
        initial={
            "profile": profile,
            "status": status if status in EligibilityResult.ResultStatus.values else "saved",
        },
    )
    if request.method == "POST" and form.is_valid():
        values = dict(form.cleaned_data)
        selected = values.pop("profile")
        try:
            result = track_post(request.user, selected.pk, post.pk, **values)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Recruitment post added to your tracking records.")
            return redirect("eligibility:tracking", pk=result.pk)
    return render(
        request,
        "eligibility/tracking.html",
        {"form": form, "post": post, "active_page": "saved", "has_profiles": profile is not None},
        status=400 if form.errors else 200,
    )


@require_POST
@verified_user_required
def recheck(request):
    require_candidate(request.user)
    form = RecheckForm(request.POST, user=request.user)
    if not form.is_valid():
        return render(request, "eligibility/action_error.html", {"form": form}, status=400)
    posts = Post.objects.filter(
        notification__review_state="approved", notification__is_current=True
    ).exclude(notification__published_on__gt=evaluation_date()).order_by("pk")
    if form.cleaned_data["notification_id"]:
        posts = posts.filter(notification=form.cleaned_data["notification_id"])
    for pk in posts.values_list("pk", flat=True).iterator(chunk_size=200):
        evaluate_for_user(request.user, form.cleaned_data["profile"].pk, pk)
    messages.success(request, "Current published recruitment rechecked for your selected profile.")
    return redirect("eligibility:dashboard")
