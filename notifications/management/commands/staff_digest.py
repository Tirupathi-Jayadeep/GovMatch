"""Daily aggregate review queue and source health. No candidate or message content."""
import json
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.utils import timezone

from accounts.models import User
from notifications.management.commands.candidate_cycle import validate_delivery
from notifications.management.commands.operations_status import source_coverage
from notifications.models import Alert
from recruitment.models import IngestionRun, Notification


class Command(BaseCommand):
    help = "Preview review and delivery backlogs. Explicit production sending only."

    def add_arguments(self, parser):
        parser.add_argument("--send-email", action="store_true")

    def handle(self, *args, **options):
        now = timezone.now()
        coverage = source_coverage(now)
        problems = {code: coverage[code]["state"] for code in settings.INGESTION_ENABLED_SOURCES
                    if coverage[code]["state"] != "success"}
        failures = IngestionRun.objects.filter(
            started_at__gte=now - timedelta(days=1), status__in=["partial", "failed", "blocked"],
        ).order_by().values_list("source_code", flat=True).distinct()
        report = {
            "pending_review": Notification.objects.filter(review_state="pending").count(),
            "source_problems": problems,
            "failed_sources_last_24h": sorted(failures),
            "failed_mail": Alert.objects.filter(email_state="failed").count(),
            "stalled_mail": Alert.objects.filter(email_state="sending",
                                                  email_attempted_at__lte=now - timedelta(hours=1)).count(),
        }
        self.stdout.write(json.dumps(report, sort_keys=True))
        if not options["send_email"]:
            return
        validate_delivery()
        recipients = set(settings.REVIEW_DIGEST_RECIPIENTS)
        if not recipients:
            raise CommandError("Configure review digest recipients.")
        for address in recipients:
            validate_email(address)
            if not User.objects.filter(email=address, is_active=True, is_staff=True, is_verified=True).exists():
                raise CommandError("Digest recipients must be active verified staff.")
        message = EmailMessage(
            "GovMatch daily review and source health",
            "Check /admin/review/ for pending notices. Run operations_status for details.\n\n"
            + json.dumps(report, indent=2, sort_keys=True),
            bcc=sorted(recipients),
        )
        if message.send() != 1:
            raise CommandError("Staff digest delivery failed.")
