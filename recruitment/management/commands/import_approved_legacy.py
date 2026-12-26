"""Execute the single explicitly authorized Phase 10 snapshot after a pinned dry-run."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from recruitment.legacy_import import execute_approved_import, prepare_import
from recruitment.legacy_migration import MigrationIssue, plan_source, verify_archive


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--source", type=Path, required=True)
        parser.add_argument("--expected-source-sha256", required=True)
        parser.add_argument("--archive-root", type=Path, required=True)
        parser.add_argument("--target-database", required=True)
        parser.add_argument("--approved-checkpoint", required=True)
        parser.add_argument("--expected-target-sha256", required=True)
        parser.add_argument("--expected-plan-sha256", required=True)

    def handle(self, *args, **options):
        try:
            plan = plan_source(options["source"], options["expected_source_sha256"])
            archive = verify_archive(options["archive_root"], plan)
            prepared = prepare_import(plan, options["target_database"], archive)
            result = execute_approved_import(
                prepared,
                checkpoint=options["approved_checkpoint"],
                expected_target_sha256=options["expected_target_sha256"],
                expected_plan_sha256=options["expected_plan_sha256"],
            )
            self.stdout.write(json.dumps(result, indent=2))
        except MigrationIssue as exc:
            raise CommandError(str(exc) + "; stopped; no automatic retry") from None
        except Exception as exc:
            raise CommandError(
                "Import attempt stopped: " + type(exc).__name__ + "; inspect recovery state; do not retry"
            ) from None
