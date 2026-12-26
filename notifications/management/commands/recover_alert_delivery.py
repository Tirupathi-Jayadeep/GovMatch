"""Inspect stuck claims or explicitly resolve delivery using provider evidence."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from notifications.models import Alert
from notifications.recovery import recover_delivery


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--alert", type=int)
        parser.add_argument("--claim")
        parser.add_argument("--action", choices=["retry", "sent", "suppress"])
        parser.add_argument("--operator")
        parser.add_argument("--evidence")
        parser.add_argument("--workers-stopped", action="store_true")
        parser.add_argument("--not-delivered", action="store_true")

    def handle(self, *args, **options):
        if not options["action"]:
            for row in (
                Alert.objects.filter(
                    email_state__in=["sending", "failed"],
                    email_attempted_at__lte=timezone.now() - timedelta(hours=1),
                )
                .values("pk", "email_state", "email_claim", "email_attempted_at")
                .iterator()
            ):
                self.stdout.write(
                    f"{row['pk']} {row['email_state']} claim={row['email_claim'] or 'none'} attempted={row['email_attempted_at'].isoformat()}"
                )
            return
        if not all(options[key] for key in ["alert", "claim", "operator", "evidence"]):
            raise CommandError("Resolution requires --alert, --claim, --operator and --evidence")
        try:
            recover_delivery(
                options["alert"],
                expected_claim=options["claim"],
                action=options["action"],
                operator=options["operator"],
                evidence=options["evidence"],
                workers_stopped=options["workers_stopped"],
                not_delivered=options["not_delivered"],
            )
        except (ValidationError, Alert.DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write("Delivery resolution recorded; no email sent.")
