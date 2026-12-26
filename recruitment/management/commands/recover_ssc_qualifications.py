"""Resumable, read-only SSC qualification recovery for staff review."""
from collections import Counter
import json

from django.core.management.base import BaseCommand, CommandError

from recruitment.ingestion import ssc_qualifications as q
from recruitment.ingestion.ssc_clauses import clause_groups
from recruitment.ingestion.http import SafeHTTPClient, IngestionError
from recruitment.ingestion.ssc_evidence import load_index


class Command(BaseCommand):
    help = "Check the Phase XIV directory, collect a bounded subject batch or inspect receipts."

    def add_arguments(self, parser):
        action = parser.add_mutually_exclusive_group()
        action.add_argument("--directory", action="store_true")
        action.add_argument("--fetch", type=int, metavar="COUNT")
        action.add_argument("--code", type=str.upper)

    def handle(self, *args, **options):
        try:
            index = load_index()
            if options["directory"]:
                with SafeHTTPClient() as client:
                    data = q.validate_inventory(q.collect(client, index))
                q.save(q.folder() / "directory.json", data)
            else:
                data = q.inventory()
            if options["fetch"] is not None:
                with SafeHTTPClient() as client:
                    result = q.recover(client, data, options["fetch"])
            elif options["code"]:
                code = options["code"]
                result = {"code": code, "review_required": True, "status": index[code]["status"],
                          **q.inspect_code(index[code], data)}
            else:
                states, metrics = Counter(), Counter()
                for row in index.values():
                    item = q.inspect_code(row, data)
                    states[item["state"]] += 1
                    if "clauses" in item:
                        groups = item["clauses"]
                        metrics["multiple_routes"] += len(groups["alternatives"]) > 1
                        for _, clauses in clause_groups(groups):
                            metrics["clauses"] += len(clauses)
                            metrics["service_periods"] += sum(c["months"] is not None for c in clauses)
                result = {"review_required": True, "total": len(index),
                          "states": states, "clause_maps": metrics}
        except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError,
                IngestionError) as exc:
            raise CommandError(getattr(exc, "code", "Missing or invalid SSC evidence.")) from exc
        self.stdout.write(json.dumps(result, sort_keys=True, indent=2))
