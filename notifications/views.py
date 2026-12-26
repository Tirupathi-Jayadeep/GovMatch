from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import verified_user_required
from eligibility.models import EligibilityResult
from eligibility.tracking import require_candidate
from notifications.models import Alert


@require_GET
@verified_user_required
def alert_list(request):
    require_candidate(request.user)
    alerts = Alert.objects.filter(user=request.user).select_related("post", "notification")
    history = request.GET.get("show_all") in ("1", "true")
    if not history:
        alerts = alerts.filter(dismissed=False)
    state = request.GET.get("read", "all")
    kind = request.GET.get("type", "")
    if state not in ("all", "read", "unread") or kind and kind not in Alert.AlertType.values:
        return render(
            request, "eligibility/action_error.html", {"error": "Invalid alert filter."}, status=400
        )
    if state != "all":
        alerts = alerts.filter(read_at__isnull=state == "unread")
    if kind:
        alerts = alerts.filter(type=kind)
    applications = EligibilityResult.objects.filter(
        profile__user=request.user, result_status="applied", post_id=OuterRef("post_id"),
    ).order_by("pk")
    alerts = alerts.annotate(application_id=Subquery(applications.values("pk")[:1]))
    params = request.GET.copy()
    params.pop("page", None)
    return render(
        request,
        "notifications/alerts.html",
        {
            "page_obj": Paginator(alerts.order_by("-created_at", "-pk"), 20).get_page(
                request.GET.get("page")
            ),
            "querystring": params.urlencode(),
            "history": history,
            "read_filter": state,
            "types": Alert.AlertType.choices,
            "type_filter": kind,
            "unread_count": Alert.objects.filter(
                user=request.user, dismissed=False, read_at__isnull=True
            ).count(),
            "active_page": "alerts",
        },
    )


@require_POST
@verified_user_required
def alert_action(request, pk, action):
    require_candidate(request.user)
    alert = get_object_or_404(Alert.objects.filter(user=request.user), pk=pk)
    if action not in ("read", "unread", "dismiss"):
        return render(
            request,
            "eligibility/action_error.html",
            {"error": "Unsupported alert action."},
            status=400,
        )
    query = Alert.objects.filter(pk=alert.pk, user=request.user)
    if action == "read":
        query.filter(read_at__isnull=True).update(read_at=timezone.now())
    elif action == "unread":
        query.filter(dismissed=False).update(read_at=None)
    else:
        query.update(dismissed=True, read_at=Coalesce("read_at", timezone.now()))
    messages.success(request, "Alert updated.")
    return redirect("notifications:list")


@require_POST
@verified_user_required
def alert_all(request, action):
    require_candidate(request.user)
    alerts = Alert.objects.filter(user=request.user)
    if action == "read":
        alerts.filter(read_at__isnull=True).update(read_at=timezone.now())
    elif action == "dismiss":
        alerts.update(dismissed=True, read_at=Coalesce("read_at", timezone.now()))
    else:
        return render(
            request,
            "eligibility/action_error.html",
            {"error": "Unsupported alert action."},
            status=400,
        )
    messages.success(request, "Your alerts were updated.")
    return redirect("notifications:list")
