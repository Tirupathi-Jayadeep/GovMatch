"""One scheduled pass. Never send mail as an implicit side effect of matching."""

import json
import os
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.utils import timezone

from notifications.models import Alert
from notifications.services import (
    deliver_pending_alerts,
    process_preparation_alerts,
    process_recruitment_alerts,
    process_reminders,
)


def validate_delivery():
    if not (
        settings.ENVIRONMENT == "production" and not settings.DEBUG
        and settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        and settings.EMAIL_HOST and settings.EMAIL_USE_TLS != settings.EMAIL_USE_SSL
        and os.getenv("SMTP_FROM_EMAIL") == settings.DEFAULT_FROM_EMAIL
    ):
        raise CommandError("Check production SMTP and explicit sender.")
    validate_email(settings.DEFAULT_FROM_EMAIL)


class Command(BaseCommand):
    help = "Refresh candidate matches, deadline reminders and optionally the production outbox."

    def add_arguments(self, parser):
        parser.add_argument("--target", required=True, choices=["development", "production"])
        parser.add_argument("--send-email", action="store_true")
        parser.add_argument("--email-limit", type=int, default=500)

    def handle(self, *args, **options):
        production = options["target"] == "production"
        if options["target"] != settings.ENVIRONMENT or (
            not production and not settings.DB_IS_LOCAL
        ):
            raise CommandError("Candidate cycle environment mismatch.")
        send = options["send_email"]
        if send:
            validate_delivery()
            if not 1 <= options["email_limit"] <= 5000:
                raise CommandError("Check delivery batch size.")

        # Invalidate the previous success marker before processing. Never log recipients.
        path = settings.INGESTION_LOG_PATH.with_name("candidate-cycle.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        report = {"target": options["target"], "started_at": timezone.now().isoformat(),
                  "status": "incomplete", "delivery_enabled": send}

        def write():
            temp = path.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
            temp.replace(path)

        write()
        report["reminders"] = process_reminders()
        report["matches"] = process_recruitment_alerts(incremental=True)
        report["preparation"] = process_preparation_alerts()
        if send:
            report["delivery"] = deliver_pending_alerts(
                limit=options["email_limit"], versioned_only=True
            )
        pending = Alert.objects.filter(email_state="pending")
        report["pending"] = pending.count()
        report["failed"] = Alert.objects.filter(email_state="failed").count()
        report["stalled"] = Alert.objects.filter(
            email_state="sending", email_attempted_at__lte=timezone.now() - timedelta(hours=1),
        ).count()
        report["deferred"] = pending.filter(retry_after__gt=timezone.now()).count()
        error = report["matches"].get("errors") or send and (
            report["delivery"]["failed"] or report["stalled"] or report["pending"] > report["deferred"]
        )
        report.update(status="review" if error else "ok", finished_at=timezone.now().isoformat())
        write()
        self.stdout.write(json.dumps(report, sort_keys=True))
        if error:
            raise CommandError("Review matching errors, current delivery failures and outstanding alerts.")
