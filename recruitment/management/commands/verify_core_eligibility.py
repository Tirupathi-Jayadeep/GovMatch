"""Read-only edition and candidate fact comparisons."""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from pydantic import TypeAdapter

from eligibility.core_audit import audit, receipt_categories
from eligibility.core_checks import Facts


class Command(BaseCommand):
    help = "Verify stored core PDFs and compare optional role-specific facts without saving any decision."

    def add_arguments(self, parser):
        parser.add_argument("--facts", type=Path, help="Private JSON map keyed by role ID in --details.")
        parser.add_argument("--details", action="store_true")
        parser.add_argument("--unattended", action="store_true",
                            help="Run synthetic decision controls and compare available allocation cells.")
        parser.add_argument("--refresh-railway", action="store_true",
                            help="Recheck official Annexure B PDFs without overwriting the daily receipt.")

    def handle(self, facts, details, refresh_railway=False, unattended=False, **options):
        try:
            inputs = TypeAdapter(dict[str, Facts]).validate_json(facts.read_bytes()) if facts else {}
            path = settings.INGESTION_LOG_PATH.with_name("daily-status.json")
            receipt = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            categories = receipt_categories(receipt)
            if refresh_railway:
                from recruitment.ingestion.railway_annexures import EDITIONS, je_documents, observe, observe_je

                fresh = observe()
                categories.setdefault("Railway", {})["annexures"] = fresh
                issuer = je_documents()
                if any(item["status"] == "requires_review" for item in issuer.values()):
                    categories["Railway"]["je_review_required"] = True
                if all(row["status"] == "verified_original" for row in fresh.values()):
                    categories["Railway"]["je_document"] = observe_je()
            result = audit(categories, inputs, details=details or bool(facts) or unattended)
            if unattended:
                from eligibility.unattended import verify

                verify(result)
                if not details and not inputs:
                    result.pop("roles")
            if refresh_railway:
                statuses = {cen: fresh.get(cen, {}).get("status", "not_checked") for cen in EDITIONS}
                result["railway_refresh"] = statuses
                result["je_issuer_documents"] = issuer
                result["je_document"] = categories["Railway"].get("je_document", {"status": "not_checked"})
        except (OSError, ValueError, TypeError, AttributeError):
            raise CommandError("Check the daily receipt, private facts format and available role keys.") from None
        result["receipt_time"] = receipt.get("finished_at")
        self.stdout.write(json.dumps(result, indent=2))
        if result["failures"]:
            raise CommandError("Some original documents require evidence review.")
