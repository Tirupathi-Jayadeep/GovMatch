"""Archive approved legacy conflicts or produce a PostgreSQL read-only dry run."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from recruitment.legacy_migration import (
    MigrationIssue,
    archive_only,
    check_private_root,
    dry_run,
    plan_source,
    read_target,
    verify_archive,
)


class Command(BaseCommand):
    help = __doc__ + " This planning/archive command never imports active records."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=Path, required=True)
        parser.add_argument("--expected-source-sha256", required=True)
        parser.add_argument("--target-database", required=True)
        parser.add_argument("--archive-root", type=Path, required=True)
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument("--dry-run", action="store_true")
        modes.add_argument("--archive-only", action="store_true")
        modes.add_argument("--verify-archive", action="store_true")
        parser.add_argument(
            "--prepare-import",
            action="store_true",
            help="Read-only typed prerequisite/executor preparation",
        )
        parser.add_argument("--expected-archive-manifest-sha256")

    def handle(self, *args, **options):
        try:
            if options["prepare_import"] and options["archive_only"]:
                raise MigrationIssue("preparation_cannot_write_archive")
            root = check_private_root(options["archive_root"])
            plan = plan_source(options["source"], options["expected_source_sha256"])
            before = read_target(options["target_database"])
            verification = None
            if options["archive_only"]:
                verification = archive_only(root, plan)
            elif options["verify_archive"] or (root / plan["source_sha256"]).exists():
                verification = verify_archive(root, plan)
            report = dry_run(plan, before, archive_verified=bool(verification))
            if verification:
                report["archive"] = verification
            if options["prepare_import"]:
                if (
                    not verification
                    or verification["manifest_sha256"]
                    != options["expected_archive_manifest_sha256"]
                ):
                    raise MigrationIssue("approved_archive_manifest_required")
                from recruitment.legacy_import import prepare_import

                prepared = prepare_import(plan, options["target_database"], verification)
                report["import_preparation"] = prepared["summary"]
                report["critical_conflicts"] = prepared["summary"]["failures"]
                report["warnings"] = ["active_import_not_authorized"]
                if prepared["summary"]["ledger_tables_missing"]:
                    report["warnings"].append("staged_ledger_schema_not_applied")
            if read_target(options["target_database"]) != before:
                raise MigrationIssue("target_changed_during_checkpoint")
            if options["archive_only"]:
                report["mode"] = "archive-only"
            elif options["verify_archive"]:
                report["mode"] = "verify-archive"
            self.stdout.write(json.dumps(report, indent=2))
            if report["critical_conflicts"]:
                raise CommandError("Dry-run found target conflicts; no active import performed.")
        except CommandError:
            raise
        except MigrationIssue as exc:
            raise CommandError(str(exc)) from None
        except Exception as exc:
            # SQLite/parser/driver exceptions can contain private row values or paths.
            raise CommandError("Legacy checkpoint failed safely: " + type(exc).__name__) from None
