"""Authentication, Candidate Profile, and Account Settings views for GovMatch."""

from datetime import timedelta
import secrets
import urllib.parse

from django.conf import settings
from django.contrib.auth import authenticate, logout as django_logout, update_session_auth_hash
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_POST, require_http_methods
import httpx

from accounts.decorators import admin_required, verified_user_required
from accounts.challenges import issue_challenge, consume_challenge
from django.core.exceptions import ValidationError
from django.core.validators import validate_email, URLValidator
from django.contrib.auth.password_validation import validate_password
from accounts.enrollment import complete_enrollment, issue_enrollment
from accounts.email import send_email_changed_notice, send_otp_email, send_password_reset_email
from accounts.forms import (
    ChangePasswordForm,
    CompleteRegistrationForm,
    DeleteAccountForm,
    EmailChangeRequestForm,
    ForgotPasswordForm,
    LoginForm,
    NotificationPreferencesForm,
    ProfileForm,
    RegistrationForm,
    ServicePeriods,
    ResetPasswordForm,
    UpdateAccountForm,
)
from accounts.models import Profile, User, UserSession
from accounts.reauthentication import (
    ACTIONS,
    confirm_action,
    email_change_binding,
    issue_confirmation,
    limit_confirmation,
    lock_current_user,
    needs_mailbox_proof,
    rotate_current_device,
)
from accounts.security import (
    generate_token,
    get_client_ip,
    hash_value,
    is_safe_next_url,
    login_with_session,
    logout_and_revoke,
    rate_limiter,
    revoke_all_user_sessions,
    revoke_other_user_sessions,
)
def _issue_otp_and_redirect(request, user: User, purpose: str, notice: str) -> object:
    user, code, status = issue_challenge(user.pk, purpose)
    request.session["pending_auth_user_id"] = user.pk
    request.session["pending_display_email"] = user.email
    request.session["otp_purpose"] = purpose
    if code:
        send_otp_email(user.email, code, "Two-Step Verification")
        request.session["otp_sent_at"] = user.otp_last_sent_at.timestamp()
    return redirect(f"/auth/verify-otp?notice={notice if code else status}")


def _get_active_profile(user: User) -> Profile | None:
    """Return active Profile strictly owned by the authenticated user (no orphan adoption)."""
    profile = Profile.objects.filter(user=user, is_active=True).first()
    if not profile:
        profile = Profile.objects.filter(user=user).first()
    return profile


def _enrich_profile(profile: Profile) -> dict:
    """Compute age, relaxation summary, and completion percentage for template rendering."""
    today = timezone.localdate()
    age = (
        today.year
        - profile.dob.year
        - ((today.month, today.day) < (profile.dob.month, profile.dob.day))
    )

    relaxations = []
    if profile.category == "OBC":
        relaxations.append("+3 yrs (OBC)")
    elif profile.category in ("SC", "ST"):
        relaxations.append(f"+5 yrs ({profile.category})")
    if profile.pwd:
        relaxations.append("+10 yrs (PwD)")
    if profile.ex_serviceman:
        relaxations.append("ESM (Service years + 3)")
    relaxation_text = ", ".join(relaxations) if relaxations else "No age relaxation (General)"

    filled = 0
    total_fields = 10
    checks = [
        bool(profile.full_name),
        bool(profile.dob),
        bool(profile.gender),
        bool(profile.category),
        bool(profile.state),
        bool(profile.education_level),
        bool(profile.degree),
        bool(profile.branch),
        profile.percentage is not None or profile.cgpa is not None,
        bool(profile.preferred_sectors),
    ]
    filled = sum(1 for item in checks if item)
    completion_pct = int((filled / total_fields) * 100) if total_fields else 0

    return {
        "id": profile.id,
        "full_name": profile.full_name or "",
        "dob": profile.dob,
        "age": age,
        "gender": profile.gender or "",
        "category": profile.category or "",
        "state": profile.state or "",
        "education_level": profile.education_level or "",
        "degree": profile.degree or "",
        "branch": profile.branch or "",
        "percentage": profile.percentage,
        "cgpa": profile.cgpa,
        "experience": profile.experience or "",
        "preferred_sectors": profile.preferred_sectors or "",
        "relaxation_text": relaxation_text,
        "completion_pct": completion_pct,
    }


# ---------------------------------------------------------------------------
# Authentication Views
# ---------------------------------------------------------------------------


def login_view(request):
    """Handle candidate and admin sign-in with rate limiting, email verification, and 2FA."""
    if request.user.is_authenticated and request.user.is_verified:
        return redirect(settings.LOGIN_REDIRECT_URL)

    is_google_configured = bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)
    notice = request.GET.get("notice", "")
    logged_out = request.GET.get("logged_out") == "1"
    next_url = request.GET.get("next") or request.POST.get("next", "")

    if request.method == "POST":
        raw_email = (request.POST.get("email") or "").strip().lower()
        raw_password = request.POST.get("password") or ""

        client_ip = get_client_ip(request)
        ip_key = f"login_ip:{client_ip}"
        acct_key = f"login_acct:{raw_email}"
        allowed_ip, retry_ip = rate_limiter.consume(ip_key, max_attempts=20, window_seconds=300)
        allowed_acct, retry_acct = rate_limiter.consume(
            acct_key, max_attempts=5, window_seconds=300
        )

        if not allowed_ip or not allowed_acct:
            retry_wait = max(retry_ip, retry_acct)
            return redirect(f"/auth/login?notice=too_many_attempts&retry_after={retry_wait}")

        # Reject >128 char passwords cleanly rather than silently truncating
        if len(raw_password) > 128:
            return redirect("/auth/login?notice=invalid_credentials")

        form = LoginForm(request.POST)
        if not form.is_valid():
            return redirect("/auth/login?notice=invalid_credentials")

        clean_email = form.cleaned_data["email"]
        if User.objects.filter(email=clean_email, is_verified=False).exists():
            make_password(form.cleaned_data["password"])
            return redirect("/auth/login?notice=invalid_credentials")
        user = authenticate(request, username=clean_email, password=form.cleaned_data["password"])
        if user is None or not user.is_verified:
            return redirect("/auth/login?notice=invalid_credentials")

        rate_limiter.reset(acct_key)

        if user.two_factor_enabled:
            if is_safe_next_url(next_url):
                request.session["post_auth_next"] = next_url
            return _issue_otp_and_redirect(request, user, purpose="2fa", notice="2fa_code_sent")

        login_with_session(request, user)
        if is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect("/profiles/?logged_in=1")

    return render(
        request,
        "accounts/login.html",
        {
            "is_google_configured": is_google_configured,
            "notice": notice,
            "logged_out": logged_out,
            "next_url": next_url if is_safe_next_url(next_url) else "",
        },
    )


def _start_enrollment(request, email, *, recovery_notice=False):
    allowed_ip, _ = rate_limiter.consume(f"register_ip:{get_client_ip(request)}", 10, 600)
    allowed_email, _ = rate_limiter.consume(f"register_email:{email}", 5, 600)
    if request.session.get("enrollment_email") != email:
        request.session.pop("enrollment_generation", None)
    request.session["enrollment_email"] = email
    if allowed_ip and allowed_email:
        generation, verified = issue_enrollment(email)
        if generation:
            request.session.cycle_key()
            request.session["enrollment_generation"] = generation
        if verified and recovery_notice:
            forgot_url = request.build_absolute_uri(reverse("accounts:forgot_password"))
            send_password_reset_email(email, forgot_url)
    return redirect("accounts:complete_registration")


@require_http_methods(["GET", "POST"])
def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        return _start_enrollment(request, form.cleaned_data["email"], recovery_notice=True)
    return render(request, "accounts/register.html", {"form": form})


@require_POST
def resend_registration_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    email = request.session.get("enrollment_email")
    if not email:
        return redirect("accounts:register")
    return _start_enrollment(request, email)


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def complete_registration_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:profile")
    email = request.session.get("enrollment_email")
    if not email:
        return redirect("accounts:register")
    form = CompleteRegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        allowed, _ = rate_limiter.consume(f"otp_verify_ip:{get_client_ip(request)}", 15, 300)
        if not allowed:
            form.add_error(None, "Too many attempts. Wait before trying again.")
        elif form.is_valid():
            try:
                user = complete_enrollment(
                    email,
                    request.session.get("enrollment_generation"),
                    (request.POST.get("otp") or "").strip(),
                    **{field: form.cleaned_data[field] for field in ("full_name", "password")},
                )
            except ValidationError as exc:
                form.add_error("password", exc)
            except IntegrityError:
                # Another account creation, including Google sign-in, can win the email key.
                if not User.objects.filter(email=email).exists():
                    raise
                form.add_error(None, "Unable to complete enrollment. Sign in or start again.")
            else:
                if user:
                    for key in (
                        "enrollment_email", "enrollment_generation", "pending_auth_user_id",
                        "pending_display_email", "otp_purpose", "otp_sent_at", "post_auth_next",
                    ):
                        request.session.pop(key, None)
                    login_with_session(request, user)
                    return redirect("/profiles/?logged_in=1")
                form.add_error(None, "Code unavailable or incorrect. Request a new code and try again.")
    return render(request, "accounts/complete_registration.html", {"form": form, "email": email})


@require_http_methods(["GET", "POST"])
def verify_otp_view(request):
    user_id = request.session.get("pending_auth_user_id")
    user = User.objects.filter(pk=user_id).first() if user_id else None
    if not user or not user.is_verified or request.session.get("otp_purpose") != "2fa":
        return redirect("/auth/login")
    purpose = "2fa"
    if request.method == "POST":
        allowed, _ = rate_limiter.consume(f"otp_verify_ip:{get_client_ip(request)}", 15, 300)
        if not allowed:
            return redirect("/auth/verify-otp?notice=max_attempts")
        with transaction.atomic():
            user, status = consume_challenge(
                user_id, (request.POST.get("otp") or "").strip(), purpose
            )
            if status != "verified":
                return redirect(f"/auth/verify-otp?notice={status}")
            for key in ("pending_auth_user_id", "pending_display_email", "otp_purpose"):
                request.session.pop(key, None)
            next_url = request.session.pop("post_auth_next", "")
            login_with_session(request, user)
            return redirect(next_url if is_safe_next_url(next_url) else "/profiles/?logged_in=1")
    return render(
        request,
        "accounts/verify_otp.html",
        {
            "target_email": user.email,
            "notice": request.GET.get("notice", ""),
            "purpose": purpose,
        },
    )


@require_POST
def resend_otp_view(request):
    user_id = request.session.get("pending_auth_user_id")
    purpose = request.session.get("otp_purpose")
    if not user_id or purpose != "2fa":
        return redirect("/auth/login")
    user = User.objects.filter(pk=user_id).first()
    if user is None or not user.is_verified:
        return redirect("/auth/login")
    return _issue_otp_and_redirect(request, user, purpose, "code_resent")


@transaction.atomic
@require_http_methods(["GET", "POST"])
def forgot_password_view(request):
    """Handle password recovery with rate limiting and anti-enumeration uniform response."""
    notice = request.GET.get("notice", "")
    if request.method == "POST":
        client_ip = get_client_ip(request)
        ip_key = f"forgot_ip:{client_ip}"
        allowed, _ = rate_limiter.consume(ip_key, max_attempts=10, window_seconds=600)
        if not allowed:
            return redirect("/auth/forgot-password?notice=link_sent")

        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            clean_email = form.cleaned_data["email"]
            user = (
                User.objects.select_for_update()
                .filter(email=clean_email, is_active=True, is_verified=True).first()
            )
            if user:
                raw_token = generate_token(32)
                user.reset_token = hash_value(raw_token)
                user.reset_token_expires_at = timezone.now() + timedelta(minutes=15)
                user.save(update_fields=["reset_token", "reset_token_expires_at"])

                reset_url = (
                    request.build_absolute_uri(reverse("accounts:reset_password"))
                    + f"?token={urllib.parse.quote(raw_token)}"
                )
                transaction.on_commit(lambda: send_password_reset_email(clean_email, reset_url))

        return redirect("/auth/forgot-password?notice=link_sent")

    return render(request, "accounts/forgot_password.html", {"notice": notice})


@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def reset_password_view(request):
    """Reset password using hashed single-use 15-minute token and revoke all sessions."""
    if request.method == "GET":
        token = request.GET.get("token", "").strip()
        if not token:
            return redirect("/auth/login?notice=invalid_reset_link")
        return render(
            request,
            "accounts/reset_password.html",
            {
                "token": token,
                "notice": request.GET.get("notice", ""),
            },
        )

    token = (request.POST.get("token") or "").strip()
    new_pw = request.POST.get("new_password") or ""
    confirm_pw = request.POST.get("confirm_password") or ""

    if not token:
        return redirect("/auth/login?notice=invalid_reset_link")

    encoded_tok = urllib.parse.quote(token)
    if len(new_pw) < 8:
        return redirect(f"/auth/reset-password?token={encoded_tok}&notice=too_short")
    if len(new_pw) > 128:
        return redirect(f"/auth/reset-password?token={encoded_tok}&notice=too_long")
    if new_pw != confirm_pw:
        return redirect(f"/auth/reset-password?token={encoded_tok}&notice=mismatch")

    form = ResetPasswordForm(request.POST)
    if not form.is_valid():
        return redirect(f"/auth/reset-password?token={encoded_tok}&notice=password_weak")

    token_hash = hash_value(token)
    with transaction.atomic():
        user = User.objects.select_for_update().filter(reset_token=token_hash).first()
        if not user or not user.is_active or not user.is_verified or not user.reset_token_expires_at:
            return redirect("/auth/login?notice=invalid_reset_token")

        if timezone.now() >= user.reset_token_expires_at:
            return redirect("/auth/login?notice=reset_token_expired")

        try:
            validate_password(new_pw, user)
        except ValidationError:
            return redirect(f"/auth/reset-password?token={encoded_tok}&notice=password_weak")
        user.set_password(new_pw)
        user.reset_token = None
        user.reset_token_expires_at = None
        user.save(update_fields=["password", "reset_token", "reset_token_expires_at"])
        revoke_all_user_sessions(user)

    request.session.flush()
    return redirect("/auth/login?notice=password_reset_confirmed")


@require_GET
def google_login_view(request):
    """Initiate Google OAuth 2.0 authorization request with CSRF state parameter."""
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return redirect("/auth/login?notice=config_needed")

    state = generate_token(32)
    request.session["oauth_state"] = state
    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "response_type": "code",
        "scope": "openid email profile",
        "redirect_uri": redirect_uri,
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
    return redirect(auth_url)


@require_GET
def google_callback_view(request):
    """Handle Google OAuth callback validating state, verified email, and google_sub binding."""
    expected_state = request.session.pop("oauth_state", None)
    state = request.GET.get("state")
    code = request.GET.get("code")

    if not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return HttpResponseBadRequest("Invalid OAuth state parameter (potential CSRF attack).")

    if not code:
        return HttpResponseBadRequest("Missing authorization code from Google.")

    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    try:
        with httpx.Client(timeout=15.0) as client:
            token_resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if token_resp.status_code != 200:
                return redirect("/auth/login?notice=oauth_failed")

            access_token = token_resp.json().get("access_token")
            if not isinstance(access_token, str) or not access_token:
                return redirect("/auth/login?notice=oauth_failed")
            userinfo_resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_resp.status_code != 200:
                return redirect("/auth/login?notice=profile_failed")
            info = userinfo_resp.json()
    except Exception:
        return redirect("/auth/login?notice=oauth_failed")

    if not isinstance(info, dict):
        return HttpResponseBadRequest("Invalid Google identity response.")
    email = info.get("email")
    if not email:
        return HttpResponseBadRequest("Google account did not return an email address.")
    if info.get("email_verified") is not True:
        return HttpResponseBadRequest("Google account email is not verified.")

    if not isinstance(email, str):
        return HttpResponseBadRequest("Invalid Google identity response.")
    clean_email = email.strip().lower()
    sub = info.get("sub")
    name = info.get("name", "")
    name = "" if name is None else name
    picture = info.get("picture", "")
    picture = "" if picture is None else picture

    if (
        not isinstance(sub, str)
        or not sub
        or len(sub) > 100
        or not isinstance(name, str)
        or len(name) > 200
        or not isinstance(picture, str)
        or len(picture) > 500
    ):
        return HttpResponseBadRequest("Invalid Google identity response.")
    try:
        validate_email(clean_email)
        if len(clean_email) > 255:
            raise ValidationError("Invalid email")
        if picture:
            URLValidator(schemes=["https"])(picture)
    except ValidationError:
        return HttpResponseBadRequest("Invalid Google identity response.")

    try:
        with transaction.atomic():
            user = (
                User.objects.select_for_update().filter(google_sub=sub).first()
                or User.objects.select_for_update().filter(email=clean_email).first()
            )
            if user is None:
                user = User.objects.create_user(
                    email=clean_email,
                    password=None,
                    full_name=name,
                    picture_url=picture,
                    google_sub=sub,
                    role=User.Role.CANDIDATE,
                    is_verified=True,
                )
                user.set_unusable_password()
                user.save(update_fields=["password"])
            else:
                if not user.is_active:
                    return redirect("/auth/login?notice=oauth_failed")
                if user.google_sub and user.google_sub != sub:
                    return redirect("/auth/login?notice=oauth_conflict")

                # Prevent pre-hijack of an unverified local registration by wiping local password
                if not user.is_verified:
                    if user.role != User.Role.CANDIDATE or user.is_staff or user.is_superuser:
                        return redirect("/auth/login?notice=oauth_conflict")
                    user.set_unusable_password()
                    user.otp_code = user.otp_purpose = user.otp_target = None
                    user.otp_expires_at = None
                    user.otp_attempts = 0
                    user.reset_token = user.reset_token_expires_at = None

                user.google_sub = sub
                user.is_verified = True
                if name:
                    user.full_name = name
                if picture:
                    user.picture_url = picture
                user.save()

            profile = _get_active_profile(user)
            if profile and not profile.full_name and name:
                profile.full_name = name
                profile.save(update_fields=["full_name"])

    except IntegrityError:
        return redirect("/auth/login?notice=oauth_conflict")

    if user.two_factor_enabled:
        return _issue_otp_and_redirect(request, user, "2fa", "2fa_code_sent")
    login_with_session(request, user)
    return redirect("/profiles/?logged_in=1")


@require_POST
def logout_view(request):
    """POST-only logout revoking server-side UserSession and flushing Django session."""
    logout_and_revoke(request)
    return redirect("/?logged_out=1")


# ---------------------------------------------------------------------------
# Candidate Profile Views (Multi-Tenant Isolated)
# ---------------------------------------------------------------------------


@verified_user_required
def profile_view(request):
    """View, create, or update candidate profile strictly owned by request.user."""
    profile = _get_active_profile(request.user)
    errors = []
    history = profile.work_history if profile else []
    periods = ServicePeriods(
        request.POST if request.method == "POST" and "work-TOTAL_FORMS" in request.POST else None,
        prefix="work", initial=history,
    )

    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile)
        valid = form.is_valid()
        if periods.is_bound:
            if not periods.is_valid():
                valid = False
                errors.append("Check the work history dates and duties.")
            elif periods.initial_form_count() != len(history) or periods.total_form_count() < len(history):
                valid = False
                errors.append("Work history changed. Reload your profile before editing.")
            else:
                form.instance.work_history = [
                    {"start": row["start"].isoformat(),
                     "end": row["end"].isoformat() if row["end"] else None,
                     "kind": row["kind"], "area": row["area"]}
                    for row in periods.cleaned_data if row and not row.get("DELETE")
                ]
        dob = form.cleaned_data.get("dob")
        if dob and any(entry["start"] <= dob.isoformat() for entry in form.instance.work_history):
            valid = False
            errors.append("Work history must begin after the date of birth.")
        if valid:
            with transaction.atomic():
                saved_profile = form.save(user=request.user)
                # Ensure other profiles for this user are inactive if multiple exist
                Profile.objects.filter(user=request.user).exclude(pk=saved_profile.pk).update(
                    is_active=False
                )
            return redirect("/profiles/?saved=1")
        for field, errs in form.errors.items():
            for err in errs:
                errors.append(f"{field}: {err}")

    saved = request.GET.get("saved") == "1"
    deleted = request.GET.get("deleted") == "1"
    enriched = _enrich_profile(profile) if profile else None
    completion_pct = enriched["completion_pct"] if enriched else 0
    active_sectors = (
        [s.strip() for s in (profile.preferred_sectors or "").split(",") if s.strip()]
        if profile
        else []
    )

    return render(
        request,
        "accounts/profile.html",
        {
            "active_page": "profile",
            "profile": profile,
            "enriched": enriched,
            "completion_pct": completion_pct,
            "active_sectors": active_sectors,
            "periods": periods,
            "credentials": form if request.method == "POST" else ProfileForm(instance=profile),
            "saved": saved,
            "deleted": deleted,
            "errors": errors,
        },
    )


@require_POST
@verified_user_required
def profile_delete_view(request):
    """Delete candidate's own profile with strict ownership isolation."""
    deleted_count, _ = Profile.objects.filter(user=request.user).delete()
    if deleted_count:
        return redirect("/profiles/?deleted=1")
    return redirect("/profiles/")


@require_GET
@verified_user_required
def profile_json_view(request):
    """Return active candidate profile JSON strictly scoped to request.user."""
    profile = _get_active_profile(request.user)
    if not profile:
        return JsonResponse({"profile": None})
    return JsonResponse(
        {
            "profile": {
                "id": profile.id,
                "profile_name": profile.profile_name,
                "full_name": profile.full_name,
                "dob": profile.dob.isoformat(),
                "gender": profile.gender,
                "category": profile.category,
                "pwd": profile.pwd,
                "ex_serviceman": profile.ex_serviceman,
                "state": profile.state,
                "education_level": profile.education_level,
                "degree": profile.degree,
                "branch": profile.branch,
                "specialization": profile.specialization,
                "percentage": profile.percentage,
                "cgpa": profile.cgpa,
                "experience": profile.experience,
                "work_history": profile.work_history,
                "preferred_sectors": profile.preferred_sectors,
            }
        }
    )


# ---------------------------------------------------------------------------
# Candidate Settings & Privacy Views
# ---------------------------------------------------------------------------


@require_GET
@verified_user_required
def settings_view(request):
    """Render candidate settings, security controls, preferences, and active sessions."""
    raw_token = request.session.get("session_token", "")
    current_token_hash = hash_value(raw_token) if raw_token else ""
    now = timezone.now()

    user_sessions = list(
        UserSession.objects.filter(user=request.user, is_active=True)
        .exclude(expires_at__lt=now)
        .order_by("-last_active")
    )
    sessions_ctx = [
        {
            "id": s.id,
            "device": s.device,
            "browser": s.browser,
            "last_active": s.last_active,
            "is_current": bool(current_token_hash and s.session_token == current_token_hash),
        }
        for s in user_sessions
    ]

    return render(
        request,
        "accounts/settings.html",
        {
            "active_page": "settings",
            "user_obj": request.user,
            "sessions": sessions_ctx,
            "notice": request.GET.get("notice", ""),
            "action": request.GET.get("action", ""),
            "pending_email": request.session.get("pending_email", ""),
            "requested_email": request.session.get("requested_email", ""),
            "needs_mailbox_proof": needs_mailbox_proof(request.user),
        },
    )


@require_POST
@verified_user_required
def update_account_view(request):
    """Update authenticated candidate display name."""
    form = UpdateAccountForm(request.POST)
    if form.is_valid():
        clean_name = form.cleaned_data["full_name"]
        with transaction.atomic():
            request.user.full_name = clean_name
            request.user.save(update_fields=["full_name"])
            Profile.objects.filter(user=request.user).update(full_name=clean_name)
        return redirect("/settings/?notice=name_updated")
    return redirect("/settings/")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def request_sensitive_code_view(request):
    action = request.POST.get("confirmation_action")
    if action not in ACTIONS:
        return HttpResponseBadRequest("Unknown account action.")
    user = lock_current_user(request)
    if user is None or not needs_mailbox_proof(user):
        return redirect("/settings/?notice=fresh_confirmation_required")
    target = ""
    if action == "change_email":
        form = EmailChangeRequestForm(request.POST)
        if not form.is_valid():
            return redirect("/settings/?notice=invalid_email")
        target = form.cleaned_data["new_email"]
        request.session["requested_email"] = target
    code = issue_confirmation(request, user, action, target)
    if not code:
        return redirect(f"/settings/?action={action}&notice=confirmation_wait")
    transaction.on_commit(lambda: send_otp_email(user.email, code, "Account Change"))
    return redirect(f"/settings/?action={action}&notice=confirmation_sent")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def request_email_change_view(request):
    form = EmailChangeRequestForm(request.POST)
    if not form.is_valid():
        return redirect("/settings/?action=change_email&notice=invalid_email")
    target = form.cleaned_data["new_email"]
    user = lock_current_user(request)
    denial = confirm_action(request, user, "change_email", target)
    if denial:
        return redirect(f"/settings/?action=change_email&notice={denial}")
    if target == user.email or User.objects.filter(email__iexact=target).exclude(pk=user.pk).exists():
        return redirect("/settings/?action=change_email&notice=email_in_use")
    _, code, status = issue_challenge(user.pk, "email_change", target=target)
    if not code:
        return redirect(
            "/settings/?action=change_email&notice="
            + ("max_attempts_exceeded" if status == "max_attempts" else status)
        )
    request.session["pending_email"] = target
    request.session["email_change_binding"] = email_change_binding(request, user, target)
    transaction.on_commit(lambda: send_otp_email(target, code, "Email Change Verification"))
    return redirect("/settings/?action=verify_email_change&notice=otp_sent")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def verify_email_change_view(request):
    target = request.session.get("pending_email")
    binding = request.session.get("email_change_binding", "")
    user = lock_current_user(request)
    if not (target and user and binding) or not secrets.compare_digest(
        binding, email_change_binding(request, user, target)
    ):
        return redirect("/settings/?notice=session_expired")
    user, status = consume_challenge(
        user.pk, (request.POST.get("otp") or "").strip(), "email_change", target=target
    )
    if status != "verified":
        return redirect(
            "/settings/?action=verify_email_change&notice="
            + {"invalid_code": "invalid_otp", "max_attempts": "max_attempts_exceeded"}.get(
                status, status
            )
        )
    if User.objects.filter(email__iexact=target).exclude(pk=user.pk).exists():
        return redirect("/settings/?notice=email_in_use")
    previous_email = user.email
    user.email = target
    user.reset_token = user.reset_token_expires_at = None
    try:
        with transaction.atomic():
            user.save(update_fields=["email", "reset_token", "reset_token_expires_at"])
    except IntegrityError:
        return redirect("/settings/?notice=email_in_use")
    request.session.pop("pending_email", None)
    request.session.pop("email_change_binding", None)
    request.session.pop("requested_email", None)
    revoke_other_user_sessions(user, request.session.get("session_token"))
    rotate_current_device(request, user)
    request.session.cycle_key()
    transaction.on_commit(lambda: send_email_changed_notice(previous_email))
    return redirect("/settings/?notice=email_changed_success")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def change_password_view(request):
    new_pw, confirm = (
        request.POST.get("new_password") or "",
        request.POST.get("confirm_password") or "",
    )
    if len(new_pw) < 8:
        return redirect("/settings/?action=change_password&notice=password_too_short")
    if len(new_pw) > 128:
        return redirect("/settings/?action=change_password&notice=password_too_long")
    if new_pw != confirm:
        return redirect("/settings/?action=change_password&notice=password_mismatch")
    form = ChangePasswordForm(request.POST)
    if not form.is_valid():
        return redirect("/settings/?action=change_password&notice=password_weak")
    user = lock_current_user(request)
    denial = confirm_action(request, user, "change_password")
    if denial:
        return redirect(f"/settings/?action=change_password&notice={denial}")
    try:
        validate_password(new_pw, user)
    except ValidationError:
        return redirect("/settings/?action=change_password&notice=password_weak")
    user.set_password(new_pw)
    user.reset_token = user.reset_token_expires_at = None
    user.save(update_fields=["password", "reset_token", "reset_token_expires_at"])
    revoke_other_user_sessions(user, request.session.get("session_token"))
    rotate_current_device(request, user)
    update_session_auth_hash(request, user)
    return redirect("/settings/?notice=password_updated_success")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def toggle_2fa_view(request):
    """Change email two-step verification after fresh confirmation."""
    user = lock_current_user(request)
    denial = confirm_action(request, user, "toggle_2fa")
    if denial:
        return redirect(f"/settings/?action=toggle_2fa&notice={denial}")
    user.two_factor_enabled = not user.two_factor_enabled
    user.save(update_fields=["two_factor_enabled"])
    revoke_other_user_sessions(user, request.session.get("session_token"))
    rotate_current_device(request, user)
    request.session.cycle_key()
    msg = "2fa_enabled" if user.two_factor_enabled else "2fa_disabled"
    return redirect(f"/settings/?notice={msg}")


@require_POST
@verified_user_required
def update_notifications_view(request):
    """Save candidate notification delivery preferences."""
    form = NotificationPreferencesForm(request.POST)
    if form.is_valid():
        request.user.notification_pref_new_jobs = form.cleaned_data["new_jobs"]
        request.user.notification_pref_deadlines = form.cleaned_data["deadline_reminder"]
        request.user.notification_pref_profile_updates = form.cleaned_data["profile_updates"]
        request.user.notification_pref_email = form.cleaned_data["email_notifications"]
        request.user.save(
            update_fields=[
                "notification_pref_new_jobs",
                "notification_pref_deadlines",
                "notification_pref_profile_updates",
                "notification_pref_email",
            ]
        )
    return redirect("/settings/?notice=notifications_saved")


@require_GET
@verified_user_required
def download_data_view(request):
    """Export candidate account, profile, and evaluations strictly scoped to request.user."""
    profile = _get_active_profile(request.user)
    eval_data = []
    if profile:
        for res in profile.eligibility_results.select_related("post").all():
            eval_data.append(
                {
                    "post_name": res.post.post_name,
                    "verdict": res.verdict,
                    "status": res.result_status,
                    "evaluated_on": res.checked_on.isoformat() if res.checked_on else None,
                    "reasons": res.reasons,
                }
            )

    payload = {
        "account": {
            "email": request.user.email,
            "full_name": request.user.full_name,
            "role": request.user.role,
            "is_verified": request.user.is_verified,
            "created_at": request.user.date_joined.isoformat(),
        },
        "candidate_profile": (
            {
                "work_history": profile.work_history,
                "dob": profile.dob.isoformat() if profile.dob else None,
                "gender": profile.gender,
                "category": profile.category,
                "degree": profile.degree,
                "branch": profile.branch,
                "percentage": profile.percentage,
                "state": profile.state,
            }
            if profile
            else None
        ),
        "eligibility_evaluations": eval_data,
        "exported_at": timezone.now().isoformat(),
    }

    response = JsonResponse(payload, json_dumps_params={"indent": 2})
    response["Content-Disposition"] = (
        f'attachment; filename="govmatch-candidate-data-{request.user.id}.json"'
    )
    return response


@require_POST
@verified_user_required
def signout_other_devices_view(request):
    """Deactivate all active UserSession rows except current device."""
    revoke_other_user_sessions(request.user, request.session.get("session_token"))
    return redirect("/settings/?notice=sessions_signed_out")


@require_POST
@verified_user_required
def revoke_single_session_view(request, session_id: int):
    """Revoke a specific device session strictly owned by request.user."""
    UserSession.objects.filter(pk=session_id, user=request.user, is_active=True).update(
        is_active=False
    )
    return redirect("/settings/?notice=session_revoked")


@sensitive_post_parameters()
@require_POST
@verified_user_required
@limit_confirmation
@transaction.atomic
def delete_account_view(request):
    """Permanently delete the freshly confirmed account and its dependent data."""
    form = DeleteAccountForm(request.POST)
    confirm_val = form.cleaned_data["confirm"].strip().lower() if form.is_valid() else ""
    if confirm_val != "delete":
        return redirect("/settings/?action=delete_account&notice=delete_confirmation_required")
    user = lock_current_user(request)
    denial = confirm_action(request, user, "delete_account")
    if denial:
        return redirect(f"/settings/?action=delete_account&notice={denial}")
    user.delete()
    django_logout(request)
    return redirect("/auth/login?notice=account_deleted")


@require_GET
@admin_required
def admin_access_check_view(request):
    """Protected endpoint verifying role-based admin authorization in Phase 4."""
    return JsonResponse(
        {"status": "ok", "admin_email": request.user.email, "role": request.user.role}
    )
