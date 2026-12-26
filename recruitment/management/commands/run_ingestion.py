"""Run enabled official source ingestion outside the web process."""

import json
import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.runner import run_ingestion
from recruitment.ingestion.scrapers import SCRAPERS


class Command(BaseCommand):
    help = "Discover official notifications, validate PDFs and stage extracted posts for review."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=str.upper, choices=sorted(SCRAPERS))
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Fetch and validate without database/PDF/log writes.",
        )

    def handle(self, *args, **options):
        handler = None
        logger = logging.getLogger("recruitment.ingestion")
        old_level = logger.level
        try:
            if not options["dry_run"]:
                settings.INGESTION_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                handler = logging.FileHandler(settings.INGESTION_LOG_PATH, encoding="utf-8")
                handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
                logger.addHandler(handler)
                logger.setLevel(logging.INFO)
            results = run_ingestion(source=options["source"], dry_run=options["dry_run"])
            self.stdout.write(
                json.dumps({"dry_run": options["dry_run"], "sources": results}, indent=2)
            )
            if any(result["status"] in ("failed", "partial", "blocked") for result in results):
                raise CommandError(
                    "Ingestion incomplete. Review source error codes and ingestion history."
                )
        except IngestionError as exc:
            raise CommandError(exc.code) from None
        finally:
            if handler:
                logger.removeHandler(handler)
                handler.close()
            logger.setLevel(old_level)
