"""Inspect the reviewed SSC snapshot without modifying any candidate or notice."""

import json

from django.core.management.base import BaseCommand, CommandError

from recruitment.ingestion.ssc_evidence import (
    load_index, reconcile, report, summary, verify_documents,
)
from recruitment.models import Post


class Command(BaseCommand):
    help = "Compare a pending SSC Phase XIV post or inspect the historical review snapshot."

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group()
        target.add_argument("--post-id", type=int, help="Check a pending database post.")
        target.add_argument("--code", type=str.upper, help="Read an official code, e.g. SR10326.")
        parser.add_argument("--index", help="Pinned JSON exported by research/r16/priority/ssc_evidence.py")
        parser.add_argument("--verify-live", action="store_true", help="Compare official PDF hashes.")

    def handle(self, *args, **options):
        try:
            index = load_index(options["index"])
        except (OSError, ImportError) as exc:
            raise CommandError("SSC snapshot unavailable. Supply its reviewed JSON via --index.") from exc
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise CommandError("Invalid or changed SSC snapshot. Review the evidence before use.") from exc

        if options["post_id"] is not None:
            try:
                post = Post.objects.select_related("notification__source").get(pk=options["post_id"])
                findings = reconcile(post, index)
            except Post.DoesNotExist as exc:
                raise CommandError("Unknown post ID.") from exc
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
        elif options["code"] is not None:
            if options["code"] not in index:
                raise CommandError("Unknown SSC Phase XIV post code.")
            findings = report(index[options["code"]], index)
        else:
            findings = summary(index)

        failed = False
        if options["verify_live"]:
            records = [index[findings["code"]]] if "code" in findings else index.values()
            checks = verify_documents(records, index)
            findings["document_checks"] = checks
            failed = not checks or any(state != "matched" for state in checks.values())
        self.stdout.write(json.dumps(findings, sort_keys=True, indent=2))
        if failed:
            raise CommandError("Live PDF verification incomplete. Treat the snapshot as historical only.")
