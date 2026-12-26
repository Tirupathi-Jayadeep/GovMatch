"""GovMatch Email Service Abstraction (Audit Finding A12).

Provides unified interface for email dispatch (OTP, password reset, alerts),
with Console, Mock, and SMTP implementations.
"""

import logging
import os
from typing import Optional, Protocol, runtime_checkable

logger = logging.getLogger("govmatch.email")


@runtime_checkable
class EmailService(Protocol):
    """Abstract interface for GovMatch email deliveries."""

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str = "",
    ) -> bool:
        """Send an email to a single recipient."""
        ...

    def send_otp_email(
        self,
        recipient: str,
        otp_code: str,
        purpose: str = "Verification",
    ) -> bool:
        """Send a 6-digit numeric OTP code."""
        ...

    def send_password_reset_email(
        self,
        recipient: str,
        reset_url: str,
    ) -> bool:
        """Send a password reset link."""
        ...


class ConsoleEmailService:
    """Development and fallback email service that logs email content to the console."""

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str = "",
    ) -> bool:
        logger.info(
            "==== [DEV EMAIL DISPATCH] ====\n"
            "To: %s\n"
            "Subject: %s\n"
            "Content:\n%s\n"
            "==============================",
            to_email,
            subject,
            text_content or html_content,
        )
        return True

    def send_otp_email(
        self,
        recipient: str,
        otp_code: str,
        purpose: str = "Verification",
    ) -> bool:
        subject = f"Your GovMatch {purpose} Code: {otp_code}"
        text = (
            f"Hello,\n\n"
            f"Your GovMatch {purpose} code is: {otp_code}\n\n"
            f"This code will expire in 10 minutes. If you did not request this, please ignore this email."
        )
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{text}</p>", text_content=text)

    def send_password_reset_email(
        self,
        recipient: str,
        reset_url: str,
    ) -> bool:
        subject = "GovMatch Password Reset Request"
        text = (
            f"Hello,\n\n"
            f"You requested to reset your GovMatch password. Click the link below to set a new password:\n"
            f"{reset_url}\n\n"
            f"This link is valid for 1 hour and can only be used once."
        )
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{text}</p>", text_content=text)


class MockEmailService:
    """Test email service capturing all outgoing messages in memory."""

    def __init__(self):
        self.outbox: list[dict] = []

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str = "",
    ) -> bool:
        self.outbox.append({
            "recipient": to_email,
            "subject": subject,
            "html": html_content,
            "body": text_content or html_content,
        })
        return True

    def send_otp_email(
        self,
        recipient: str,
        otp_code: str,
        purpose: str = "Verification",
    ) -> bool:
        subject = f"Your GovMatch {purpose} Code: {otp_code}"
        body = f"Code: {otp_code} for {purpose}"
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{body}</p>", text_content=body)

    def send_password_reset_email(
        self,
        recipient: str,
        reset_url: str,
    ) -> bool:
        subject = "GovMatch Password Reset Request"
        body = f"Reset link: {reset_url}"
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{body}</p>", text_content=body)


class SMTPEmailService:
    """Production SMTP email delivery."""

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        from_email: Optional[str] = None,
    ):
        self.host = host or os.getenv("SMTP_HOST", "localhost")
        self.port = port or int(os.getenv("SMTP_PORT", "587"))
        self.username = username or os.getenv("SMTP_USER", "")
        self.password = password or os.getenv("SMTP_PASSWORD", "")
        self.from_email = from_email or os.getenv("SMTP_FROM_EMAIL", "noreply@govmatch.gov.in")

    def send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str = "",
    ) -> bool:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_email
        msg["To"] = to_email

        if text_content:
            msg.attach(MIMEText(text_content, "plain"))
        if html_content:
            msg.attach(MIMEText(html_content, "html"))

        try:
            with smtplib.SMTP(self.host, self.port, timeout=10) as server:
                if self.port in (587, 25):
                    server.starttls()
                if self.username and self.password:
                    server.login(self.username, self.password)
                server.sendmail(self.from_email, [to_email], msg.as_string())
            return True
        except Exception as exc:
            logger.error("Failed to deliver email to %s: %s", to_email, exc)
            return False

    def send_otp_email(
        self,
        recipient: str,
        otp_code: str,
        purpose: str = "Verification",
    ) -> bool:
        subject = f"GovMatch {purpose} Code: {otp_code}"
        text = f"Your GovMatch code is {otp_code}. Valid for 10 minutes."
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{text}</p>", text_content=text)

    def send_password_reset_email(
        self,
        recipient: str,
        reset_url: str,
    ) -> bool:
        subject = "GovMatch Password Reset Request"
        text = f"Click here to reset your GovMatch password: {reset_url}"
        return self.send_email(to_email=recipient, subject=subject, html_content=f"<p>{text}</p>", text_content=text)


_email_service_instance: Optional[EmailService] = None


def get_email_service() -> EmailService:
    """Factory dependency returning the configured EmailService implementation."""
    global _email_service_instance
    if _email_service_instance is None:
        env = os.getenv("ENVIRONMENT", "development").lower()
        if env == "test":
            _email_service_instance = MockEmailService()
        elif os.getenv("SMTP_HOST"):
            _email_service_instance = SMTPEmailService()
        else:
            _email_service_instance = ConsoleEmailService()
    return _email_service_instance


def set_email_service(service: EmailService) -> None:
    """Override email service for testing."""
    global _email_service_instance
    _email_service_instance = service

