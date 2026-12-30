import json

from django.core.management.base import BaseCommand, CommandError

from notifications.services import deliver_pending_alerts, process_recruitment_alerts
from accounts.models import User


class Command(BaseCommand):
    help = (
        "Evaluate published recruitment for owned profiles of active verified users and create match/update alerts."
    )

    def add_arguments(self, parser):
        parser.add_argument("--user-id", type=int, help="Process one candidate only.")
        parser.add_argument("--pair-limit", type=int, help="Maximum profile/vacancy pairs to process.")
        parser.add_argument(
            "--after", nargs=2, type=int, metavar=("PROFILE_ID", "POST_ID"),
            help="Resume after the pair printed by a previous bounded run.",
        )
        parser.add_argument(
            "--send-email", action="store_true", help="Also process the pending email outbox."
        )

    def handle(self, *args, **options):
        user_id = options["user_id"]
        if user_id is not None and (user_id < 1 or not User.objects.filter(pk=user_id).exists()):
            raise CommandError("Unknown candidate identifier.")
        pair_limit = options["pair_limit"]
        after = options["after"]
        if pair_limit is not None and pair_limit < 1:
            raise CommandError("Pair limit must be positive.")
        if after and (pair_limit is None or min(after) < 1):
            raise CommandError("Resuming requires positive IDs and a pair limit.")
        stats = process_recruitment_alerts(user_id=user_id, pair_limit=pair_limit, after=after)
        if options["send_email"]:
            stats["email"] = deliver_pending_alerts(user_id=user_id)
        self.stdout.write(json.dumps(stats, sort_keys=True))
        if stats.get("errors"):
            raise CommandError("Some candidate matches failed. Review the recorded pair IDs.")
        if stats.get("email", {}).get("failed"):
            raise CommandError(
                "Some email deliveries failed; inspect outbox state before retrying."
            )
