"""Email dispatch abstraction backed by Django's django.core.mail framework."""

import logging
import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils.html import escape

logger = logging.getLogger("govmatch.email")


class TemporaryRejection(Exception):
    """SMTP explicitly rejected this message before accepting responsibility."""


def send_alert_email(recipient: str, message: str, official_url: str) -> bool:
    """Recruitment mail contains public evidence only, never application notes or tokens."""
    connection = None
    if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
        # Local development must not dump candidate addresses into command logs.
        connection = get_connection("django.core.mail.backends.locmem.EmailBackend")
    return _send_message(
        recipient=recipient,
        subject="GovMatch recruitment update",
        text_body=f"{message}\n\nOfficial notification: {official_url}",
        html_body=f'<p>{escape(message)}</p><p><a href="{escape(official_url)}">Official notification</a></p>',
        label="recruitment_alert",
        connection=connection,
    )


def send_otp_email(recipient: str, otp_code: str, purpose: str = "Verification") -> bool:
    """Dispatch a 6-digit single-use OTP email via Django's configured email backend."""
    subject = f"Your GovMatch {purpose} Code"
    text_body = (
        f"Hello,\n\n"
        f"Your GovMatch {purpose} verification code is: {otp_code}\n\n"
        f"This code expires in 10 minutes and can only be used once. "
        f"If you did not initiate this request, you can safely ignore this email."
    )
    html_body = (
        f"<p>Hello,</p>"
        f"<p>Your GovMatch <strong>{escape(purpose)}</strong> verification code is: "
        f"<strong>{escape(otp_code)}</strong></p>"
        f"<p>This code expires in 10 minutes and can only be used once.</p>"
    )
    return _send_message(
        recipient=recipient,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        label=purpose,
    )


def send_password_reset_email(recipient: str, reset_url: str) -> bool:
    """Dispatch a single-use 15-minute password reset link via Django's email backend."""
    subject = "GovMatch Password Reset Request"
    text_body = (
        f"Hello,\n\n"
        f"You requested a password reset for your GovMatch account.\n"
        f"Open the link below within 15 minutes to set a new password:\n"
        f"{reset_url}\n\n"
        f"This link can only be used once. If you did not request a password reset, please ignore this email."
    )
    html_body = (
        f"<p>Hello,</p>"
        f"<p>You requested a password reset for your GovMatch account.</p>"
        f'<p><a href="{escape(reset_url)}">Reset GovMatch Password</a></p>'
        f"<p>This link expires in 15 minutes and can only be used once.</p>"
    )
    return _send_message(
        recipient=recipient,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        label="password_reset",
    )


def send_email_changed_notice(recipient: str) -> bool:
    body = "Your GovMatch account email address was changed. Contact support if you did not request this."
    return _send_message(
        recipient, "GovMatch account email changed", body, f"<p>{escape(body)}</p>", "email_changed"
    )


def _send_message(
    recipient: str, subject: str, text_body: str, html_body: str, label: str, connection=None
) -> bool:
    """Send multipart email without logging OTPs, tokens, or secrets."""
    if connection is None and settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
        logger.warning("Email delivery disabled for console backend (type=%s)", label)
        return False
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@govmatch.gov.in")
    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=from_email,
        to=[recipient],
        connection=connection,
    )
    msg.attach_alternative(html_body, "text/html")
    try:
        sent_count = msg.send(fail_silently=False)
        logger.info("Email dispatched (type=%s, sent=%s)", label, sent_count)
        return sent_count > 0
    except Exception as exc:
        if label == "recruitment_alert":
            if isinstance(exc, (smtplib.SMTPDataError, smtplib.SMTPSenderRefused, smtplib.SMTPConnectError)):
                if 400 <= exc.smtp_code < 500:
                    raise TemporaryRejection from None
            if isinstance(exc, smtplib.SMTPRecipientsRefused) and len(exc.recipients) == 1:
                if 400 <= next(iter(exc.recipients.values()))[0] < 500:
                    raise TemporaryRejection from None
        logger.error("Email delivery failed (type=%s): %s", label, exc.__class__.__name__)
        return False
