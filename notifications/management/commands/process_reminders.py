import json

from django.core.management.base import BaseCommand, CommandError

from notifications.services import deliver_pending_alerts, process_reminders
from accounts.models import User


class Command(BaseCommand):
    help = "Create owned, idempotent deadline reminders using IST and candidate preferences."

    def add_arguments(self, parser):
        parser.add_argument("--user-id", type=int, help="Process one candidate only.")
        parser.add_argument(
            "--send-email", action="store_true", help="Also process the pending email outbox."
        )

    def handle(self, *args, **options):
        user_id = options["user_id"]
        if user_id is not None and (user_id < 1 or not User.objects.filter(pk=user_id).exists()):
            raise CommandError("Unknown candidate identifier.")
        stats = process_reminders(user_id=user_id)
        if options["send_email"]:
            stats["email"] = deliver_pending_alerts(user_id=user_id)
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats.get("email", {}).get("failed"):
            raise CommandError(
                "Some email deliveries failed; inspect outbox state before retrying."
            )
