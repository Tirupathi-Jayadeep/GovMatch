"""Report district review packets and optionally stage the verified Chittoor roles."""
import json
from contextlib import nullcontext
from dataclasses import asdict

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.management.base import BaseCommand, CommandError

from recruitment.ingestion.district_evidence import (
    CHITTOOR, chittoor_posts, identify, stage_chittoor, verify_documents,
)
from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.models import Notification


class Command(BaseCommand):
    help = "Inspect reviewed AP district documents and compare linked PDFs with --verify-live."

    def add_arguments(self, parser):
        parser.add_argument("--verify-live", action="store_true")
        parser.add_argument("--notice", type=int)
        parser.add_argument("--stage-chittoor", action="store_true",
                            help="Requires --notice ID. Recheck live and stage pending posts locally.")

    def handle(self, *args, **options):
        pk = options["notice"]
        if options["stage_chittoor"]:
            if not pk:
                raise CommandError("Specify --notice ID.")
            try:
                with SafeHTTPClient() as client:
                    stage_chittoor(pk, client)
            except (IngestionError, ValidationError, OSError, ObjectDoesNotExist) as exc:
                raise CommandError("Unable to verify and stage this packet.") from exc
            self.stdout.write(json.dumps({"notice": pk, "pending_posts": 4}))
            return
        notices = Notification.objects.select_related("source").filter(
            source__code__startswith="AP_", review_state="pending", is_current=True,
        ).order_by("pk")
        if pk is not None:
            notices = notices.filter(pk=pk)
        rows = []
        with (SafeHTTPClient() if options["verify_live"] else nullcontext()) as client:
            for notice in notices:
                try:
                    packet = identify(notice)
                    if client:
                        verify_documents(packet, client)
                    row = {"notice": notice.pk, **asdict(packet),
                           "verified_live": bool(client)}
                    if packet == CHITTOOR:
                        row["proposals"] = [
                            {"name": p.post_name, "seats": p.vacancies, "terms": p.pathways}
                            for p in chittoor_posts(notice)
                        ]
                except (IngestionError, ValidationError, CommandError, OSError) as exc:
                    row = {"notice": notice.pk, "error": getattr(exc, "code", "unverified")}
                rows.append(row)
        self.stdout.write(json.dumps(rows, indent=2))
        if not rows or any("error" in row for row in rows):
            raise CommandError("Some district packets could not be verified or were not found.")
