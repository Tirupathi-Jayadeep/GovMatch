"""Read-only candidate recruitment views and permission-checked human review."""

from functools import wraps

from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.views import redirect_to_login
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.views.decorators.cache import never_cache

from recruitment.forms import PathwayPreviewForm, RecruitmentFilterForm
from recruitment.ingestion.district_evidence import chittoor_form
from recruitment.deadlines import ist_now
from recruitment.models import Notification, Post
from recruitment.preparation_plans import role_details
from recruitment.validators import MAX_PDF_BYTES, pdf_location, validate_pdf_content


def recruitment_admin(user):
    return (
        user.is_authenticated
        and user.is_active
        and user.is_staff
        and user.is_verified
        and user.role == "admin"
    )


def visible_notifications(request):
    queryset = Notification.objects.all()
    if recruitment_admin(request.user) and request.user.has_perm("recruitment.view_notification"):
        return queryset
    return queryset.filter(review_state="approved").exclude(published_on__gt=ist_now().date())


def review_permission(permission):
    def decorate(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not recruitment_admin(request.user) or not request.user.has_perm(permission):
                return HttpResponseForbidden("Recruitment administrator permission required.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorate


def public_notifications():
    return (
        Notification.objects.filter(review_state="approved", is_current=True)
        .exclude(published_on__gt=ist_now().date())
        .select_related("source")
    )


def listing_context(request):
    form = RecruitmentFilterForm(request.GET)
    queryset = public_notifications().prefetch_related("posts")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            matching_posts = Post.objects.filter(
                notification_id=OuterRef("pk"), post_name__icontains=data["q"],
            )
            queryset = queryset.filter(
                Q(title__icontains=data["q"]) | Exists(matching_posts)
            )
        for field in ("source", "status"):
            if data[field]:
                queryset = queryset.filter(**{field: data[field]})
        today = timezone.localdate()
        active = ~Q(status__in=["cancelled", "error"])
        from recruitment.deadlines import expired_filter

        expired = expired_filter(today)
        availability = {
            "open": active & Q(last_date__isnull=False) & ~expired,
            "expired": active & expired,
            "closed": Q(status="cancelled"),
            "unknown": active & Q(last_date__isnull=True),
            "unavailable": Q(status="error"),
        }
        if data["availability"]:
            queryset = queryset.filter(availability[data["availability"]])
        if data["deadline_from"]:
            queryset = queryset.filter(last_date__gte=data["deadline_from"])
        if data["deadline_to"]:
            queryset = queryset.filter(last_date__lte=data["deadline_to"])
        ordering = {
            "deadline_desc": F("last_date").desc(nulls_last=True),
            "deadline": F("last_date").asc(nulls_last=True),
            "published": F("published_on").desc(nulls_last=True),
            "title": "title",
        }
        queryset = queryset.order_by(ordering[data["sort"] or "deadline_desc"], "-pk")
    else:
        queryset = queryset.none()
    page = Paginator(queryset, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return {
        "form": form,
        "page_obj": page,
        "querystring": params.urlencode(),
        "active_page": "notifications",
    }


@require_GET
def notification_list(request):
    return render(request, "recruitment/list.html", listing_context(request))


@require_GET
def notification_json(request):
    context = listing_context(request)
    form, page = context["form"], context["page_obj"]
    if not form.is_valid():
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)
    results = []
    for notification in page:
        results.append(
            {
                "id": notification.pk,
                "title": notification.title,
                "source_id": notification.source_id,
                "source": notification.source.name if notification.source else None,
                "url": notification.official_link,
                "apply_url": notification.application_link,
                "published_on": notification.published_on,
                "last_date": notification.last_date,
                "closing_time_ist": notification.closing_time,
                "age_cutoff_date": notification.age_cutoff_date,
                "status": notification.status,
                "availability": notification.availability,
                "posts": [
                    {
                        field: getattr(post, field)
                        for field in (
                            "id",
                            "post_name",
                            "vacancies",
                            "age_min",
                            "age_max",
                            "qualification_text",
                            "required_degree",
                            "required_branch",
                            "min_percentage",
                        )
                    }
                    for post in notification.posts.all()
                ],
            }
        )
    return JsonResponse(
        {
            "results": results,
            "count": page.paginator.count,
            "page": page.number,
            "pages": page.paginator.num_pages,
        }
    )


@require_GET
def notification_detail(request, pk):
    notification = get_object_or_404(
        visible_notifications(request).select_related("source").prefetch_related("posts"),
        pk=pk,
    )
    return render(
        request,
        "recruitment/detail.html",
        {
            "notification": notification,
            "district_form": chittoor_form(notification),
            "active_page": "notifications",
        },
    )


@require_GET
def post_detail(request, pk):
    posts = Post.objects.select_related("notification__source")
    if not recruitment_admin(request.user) or not request.user.has_perm("recruitment.view_post"):
        posts = posts.filter(notification__review_state="approved").exclude(
            notification__published_on__gt=ist_now().date()
        )
    post = get_object_or_404(posts, pk=pk)
    return render(
        request,
        "recruitment/post.html",
        {
            "post": post,
            "notification": post.notification,
            "role_details": role_details(post),
            "district_form": chittoor_form(post.notification),
            "active_page": "notifications",
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
@review_permission("recruitment.view_post")
def preview_pathways(request, pk):
    from eligibility.evaluator import Evaluator, ProfileInput
    from eligibility.services import inputs_for

    post = get_object_or_404(Post.objects.select_related("notification").exclude(pathways={}), pk=pk)
    form = PathwayPreviewForm(request.POST if request.method == "POST" else None)
    decision = None
    comparisons = []
    age_comparisons = []
    if form.is_valid():
        from recruitment.ingestion.district_evidence import age_scenarios

        now = ist_now()
        sample = ProfileInput(**form.cleaned_data)
        age_comparisons = age_scenarios(post, sample.dob)
        evaluator = Evaluator()
        decision = evaluator.evaluate(*inputs_for(sample, post), today=now.date(), clock=now.time())
        for other in post.notification.posts.exclude(pk=pk).exclude(pathways={}).order_by("pk"):
            result = evaluator.evaluate(*inputs_for(sample, other), today=now.date(), clock=now.time())
            comparisons.append((other, result))
    return render(request, "recruitment/preview_pathways.html", {
        "form": form, "post": post, "decision": decision, "comparisons": comparisons,
        "age_comparisons": age_comparisons,
    })


@require_GET
def notification_pdf(request, pk):
    notification = get_object_or_404(visible_notifications(request), pk=pk)
    handle = None
    try:
        path = pdf_location(notification.pdf_path)
        handle = path.open("rb")
        content = handle.read(MAX_PDF_BYTES + 1)
        validate_pdf_content(content)
        handle.seek(0)
    except (ValidationError, OSError, ValueError):
        if handle:
            handle.close()
        raise Http404("PDF unavailable. Consult the official notification link.") from None
    response = FileResponse(
        handle,
        content_type="application/pdf",
        as_attachment=request.GET.get("view") != "1",
        filename=f"notification-{notification.pk}.pdf",
    )
    # Allow the browser's built-in PDF object viewer. Scripts, forms and embedded
    # attachments are rejected by validation before this response is constructed.
    response["Content-Security-Policy"] = (
        "default-src 'none'; object-src 'self'; frame-ancestors 'none'; form-action 'none'"
    )
    response["Cache-Control"] = "private, no-store"
    return response


@require_GET
@review_permission("recruitment.view_post")
@never_cache
def ssc_qualifications(request):
    """Inspect local, source-bound evidence. GET never contacts SSC or changes publication."""
    from urllib.parse import urlencode

    from recruitment.ingestion.http import IngestionError
    from recruitment.ingestion.ssc_evidence import load_index, report
    from recruitment.ingestion.ssc_qualifications import inspect_code, inventory

    search = request.GET.get("q", "").strip()[:120]
    scope = request.GET.get("scope", "")
    scopes = {
        "": "All codes", "unverified": "Still unverified", "withdrawn": "Withdrawn",
        "cancelled": "Cancelled", "conflicts": "Identity conflicts",
        "changed": "Additional amendments",
        "ambiguous_clauses": "Clauses needing interpretation",
        "mapped_clauses": "Mapped qualification clauses",
    }
    if scope not in scopes:
        raise Http404
    context = {
        "search": search, "scope": scope, "scopes": scopes, "active_page": "review",
        "querystring": urlencode({"q": search, "scope": scope}),
    }
    try:
        index, data = load_index(), inventory()
        rows = []
        for code, record in sorted(index.items()):
            if scope == "conflicts" and not (
                code in data["unresolved"] or record["conflicts"]
            ):
                continue
            if scope == "changed" and not record.get("revision"):
                continue
            if scope not in ("", "conflicts", "changed", "ambiguous_clauses", "mapped_clauses") and scope != record["status"]:
                continue
            if search.casefold() not in " ".join(
                [code, record["title"], record["department"]]
            ).casefold():
                continue
            if scope.endswith("_clauses") and inspect_code(record, data)["state"] != scope:
                continue
            rows.append(record)
        page = Paginator(rows, 12).get_page(request.GET.get("page"))
        page.object_list = [
            {**report(record, index), "recovered": inspect_code(record, data)}
            for record in page.object_list
        ]
        context.update(page_obj=page, observed=data["observed"])
    except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError, IngestionError):
        context["unavailable"] = True
    return render(request, "recruitment/ssc_qualifications.html", context,
                  status=503 if context.get("unavailable") else 200)


@require_GET
@review_permission("recruitment.view_post")
def review_queue(request):
    from recruitment.models import LegacyImportRecord
    from recruitment.readiness import readiness

    posts = (
        Post.objects.filter(Q(needs_review=True) | ~Q(confidence=Post.Confidence.HIGH))
        .exclude(notification__review_state="rejected")
        .select_related(
            "notification__source",
        )
        .order_by("-pk")
    )
    notices = (
        Notification.objects.filter(review_state="pending").select_related("source")
        .annotate(has_legacy_evidence=Exists(LegacyImportRecord.objects.filter(
            target_model="recruitment.Notification", target_id=OuterRef("pk")
        )))
        .prefetch_related("posts", "revisions").order_by("-pk")
    )
    historical = request.GET.get("historical") == "1"
    notices = notices.filter(has_legacy_evidence=historical)
    imported = Exists(LegacyImportRecord.objects.filter(
        target_model="recruitment.Notification", target_id=OuterRef("notification_id")
    ))
    posts = posts.filter(imported if historical else ~imported)
    notice_page = Paginator(notices, 20).get_page(request.GET.get("notice_page"))
    from recruitment.ingestion.core_evidence import GROUP, review_drafts, supplements
    from recruitment.ingestion.http import IngestionError

    for notice in notice_page:
        notice.readiness = readiness(notice, list(notice.posts.all()))
        try:
            notice.original_terms = review_drafts(notice)
            if notice.source_id:
                notice.supplement = supplements.summary(
                    notice.source.code, notice.content_hash, (notice.raw_text or "").split("\f"))
                if notice.source.code == "APPSC" and notice.content_hash == GROUP:
                    notice.supplement = ("The original age for code 05 was corrected to 18–44. "
                                         "Review the 12 November correction and the separate deadline extension.")
        except IngestionError:
            notice.readiness["blockers"].append("Recheck page evidence against the original.")
    return render(
        request,
        "recruitment/review.html",
        {
            "page_obj": Paginator(posts, 20).get_page(request.GET.get("page")),
            "active_page": "review",
            "can_approve": request.user.has_perm("recruitment.change_post"),
            "can_publish": request.user.has_perm("recruitment.publish_notification"),
            "pending_notifications": notice_page,
            "historical": historical,
            "querystring": f"notice_page={notice_page.number}&historical={int(historical)}",
        },
    )


@require_POST
@review_permission("recruitment.change_post")
def approve_post(request, pk):
    with transaction.atomic():
        post = get_object_or_404(
            Post.objects.select_for_update(of=("self",)), pk=pk
        )
        post.notification = Notification.objects.select_for_update().get(pk=post.notification_id)
        if request.POST.get("review_fingerprint") != post.review_fingerprint():
            messages.error(request, "Criteria changed or review expired. Check the current post again.")
            return redirect("recruitment:review")
        post.needs_review = False
        post.confidence = Post.Confidence.HIGH
        try:
            post.full_clean()
            post.notification.full_clean()
        except ValidationError as exc:
            messages.error(
                request, "Approval blocked. Correct the record in Admin: " + "; ".join(exc.messages)
            )
        else:
            post.save(update_fields=["needs_review", "confidence"])
            LogEntry.objects.log_action(
                user_id=request.user.pk,
                content_type_id=ContentType.objects.get_for_model(Post).pk,
                object_id=post.pk,
                object_repr=str(post),
                action_flag=CHANGE,
                change_message="Reviewed criteria; marked high confidence and cleared needs_review.",
            )
            messages.success(request, "Post criteria approved.")
    return redirect("recruitment:review")


@require_POST
@review_permission("recruitment.publish_notification")
def review_notification(request, pk):
    from recruitment.review import publish_notification, reject_notification

    decisions = {"approve": publish_notification, "reject": reject_notification}
    decision = request.POST.get("decision")
    if decision not in decisions:
        return HttpResponseForbidden("Invalid review decision.")
    get_object_or_404(Notification, pk=pk)
    try:
        decisions[decision](
            pk, actor=request.user, expected_fingerprint=request.POST.get("review_fingerprint"),
        )
    except Notification.DoesNotExist as exc:
        raise Http404 from exc
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(
            request,
            "Notification approved and published." if decision == "approve" else "Notification rejected.",
        )
    return redirect("recruitment:review")


@require_GET
@review_permission("recruitment.add_notification")
def notification_add(request):
    return redirect("admin:recruitment_notification_add")
