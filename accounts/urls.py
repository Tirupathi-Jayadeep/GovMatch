"""URL routing for GovMatch authentication, profiles, and account settings."""

from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    # Authentication workflows
    path("auth/login", views.login_view, name="login"),
    path("auth/register", views.register_view, name="register"),
    path("auth/register/complete", views.complete_registration_view, name="complete_registration"),
    path("auth/register/resend", views.resend_registration_view, name="resend_registration"),
    path("auth/verify-otp", views.verify_otp_view, name="verify_otp"),
    path("auth/resend-otp", views.resend_otp_view, name="resend_otp"),
    path("auth/forgot-password", views.forgot_password_view, name="forgot_password"),
    path("auth/reset-password", views.reset_password_view, name="reset_password"),
    path("auth/google", views.google_login_view, name="google_login"),
    path("auth/callback", views.google_callback_view, name="google_callback"),
    path("auth/logout", views.logout_view, name="logout"),

    # Candidate profile management
    path("profiles/", views.profile_view, name="profile"),
    path("profiles/delete/", views.profile_delete_view, name="profile_delete"),
    path("profiles/json/", views.profile_json_view, name="profile_json"),

    # Candidate account settings & privacy
    path("settings/", views.settings_view, name="settings"),
    path("settings/update-account", views.update_account_view, name="update_account"),
    path("settings/confirm-action", views.request_sensitive_code_view, name="request_sensitive_code"),
    path("settings/request-email-change", views.request_email_change_view, name="request_email_change"),
    path("settings/verify-email-change", views.verify_email_change_view, name="verify_email_change"),
    path("settings/change-password", views.change_password_view, name="change_password"),
    path("settings/toggle-2fa", views.toggle_2fa_view, name="toggle_2fa"),
    path("settings/notifications", views.update_notifications_view, name="update_notifications"),
    path("settings/download-data", views.download_data_view, name="download_data"),
    path("settings/signout-other-devices", views.signout_other_devices_view, name="signout_other_devices"),
    path("settings/sessions/<int:session_id>/revoke", views.revoke_single_session_view, name="revoke_session"),
    path("settings/delete-account", views.delete_account_view, name="delete_account"),

    # Role-based access check endpoint (Phase 4 authorization check)
    path("accounts/admin-check/", views.admin_access_check_view, name="admin_access_check"),
]
