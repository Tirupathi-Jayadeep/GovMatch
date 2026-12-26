"""Approved archive graphs, source preservation and PostgreSQL read-only checkpoint."""

import json
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TransactionTestCase

from accounts.models import User, UserSession
from recruitment.legacy_migration import (
    FIELDS,
    MigrationIssue,
    archive_only,
    check_private_root,
    classify,
    commit_bundle,
    dry_run,
    file_sha,
    plan_source,
    protect,
    read_source,
    read_target,
    verify_archive,
)
from scripts.package_release import is_file_forbidden


class SourceFixture:
    def __init__(self, directory):
        self.source = Path(directory) / "source.sqlite3"
        self.root = Path(directory) / "private-migration-data"
        numeric = set(
            "age_min age_max vacancies source_page otp_attempts pwd ex_serviceman is_active is_verified two_factor_enabled robots_ok needs_review dismissed notification_pref_new_jobs notification_pref_profile_updates notification_pref_email".split()
        )
        with closing(sqlite3.connect(self.source)) as db, db:
            for table, columns in FIELDS.items():
                definitions = []
                for column in columns.split():
                    kind = (
                        "INTEGER"
                        if column == "id" or column.endswith("_id") or column in numeric
                        else "TEXT"
                    )
                    if column in {"min_percentage", "percentage", "cgpa"}:
                        kind = "REAL"
                    definitions.append(
                        '"'
                        + column
                        + '" '
                        + kind
                        + (" PRIMARY KEY" if column in {"id", "version_num"} else "")
                    )
                db.execute('CREATE TABLE "' + table + '" (' + ",".join(definitions) + ")")
        self.add(
            "users",
            id=1,
            email="source-admin@example.invalid",
            role="admin",
            hashed_password="DO-NOT-ARCHIVE-PASSWORD",
            otp_code="DO-NOT-ARCHIVE-OTP",
            reset_token="DO-NOT-ARCHIVE-RESET",
        )
        self.add(
            "users",
            id=2,
            email="source-owner@example.invalid",
            role="candidate",
            hashed_password="DO-NOT-ARCHIVE-PASSWORD",
        )
        self.add(
            "sources",
            id=1,
            name="SSC",
            base_url="https://ssc.gov.in",
            notifications_url="https://ssc.gov.in/notices",
        )
        for number in (1, 17, 31):
            self.add(
                "notifications",
                id=number,
                source_id=1,
                title="Synthetic notice",
                url="https://example.org/not-official"
                if number == 17
                else f"https://ssc.gov.in/{number}.pdf",
                status="new",
                ingested_by="manual",
            )
        for number, notice, low, high in (
            (1, 1, 18, 30),
            (2, 31, 18, 30),
            (3, 31, 40, 20),
            (4, 17, 18, 30),
        ):
            self.add(
                "posts",
                id=number,
                notification_id=notice,
                post_name=f"Role {number}",
                age_min=low,
                age_max=high,
            )
        for number, owner in ((1, None), (2, 2)):
            self.add("profiles", id=number, user_id=owner, dob="2000-01-01", is_active=1)
            for vacancy in range(1, 5):
                self.add(
                    "eligibility_results",
                    id=(number - 1) * 4 + vacancy,
                    profile_id=number,
                    post_id=vacancy,
                    verdict="check",
                    reasons="Preserve original historical reason",
                    criteria_hash="a" * 64,
                    checked_on="2026-01-01 10:00:00",
                    result_status="applied" if number == 1 and vacancy in (1, 2) else "pending",
                    applied_on="2026-01-02 10:00:00" if number == 1 and vacancy in (1, 2) else None,
                    application_ref="original-reference" if vacancy == 1 else None,
                )
        for number in (1, 2):
            self.add(
                "alerts",
                id=number,
                type="new_check",
                user_id=None,
                notification_id=1,
                post_id=1,
                message="Original alert",
                created_at="2026-01-01 10:00:00",
                dismissed=0,
            )
            self.add(
                "user_sessions",
                id=number,
                user_id=number,
                session_token="DO-NOT-ARCHIVE-SESSION",
                is_active=1,
                device="Original device",
                browser="Original browser",
                last_active="2026-01-01 10:00:00",
            )
        self.add("alembic_version", version_num="original-version")

    def add(self, table, **values):
        row = dict.fromkeys(FIELDS[table].split()) | values
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute(
                'INSERT INTO "'
                + table
                + '" ('
                + ",".join('"' + key + '"' for key in row)
                + ") VALUES ("
                + ",".join("?" for _ in row)
                + ")",
                list(row.values()),
            )

    def plan(self):
        return plan_source(self.source, file_sha(self.source))

    def change(self, sql):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute(sql)


class ArchiveGraphTests(SimpleTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.fixture = SourceFixture(self.temporary.name)

    def test_closure_and_dispositions_reconcile_without_double_counting(self):
        plan = self.fixture.plan()
        self.assertEqual(sum(row["source"] for row in plan["counts"].values()), 25)
        self.assertEqual(sum(row["archived"] for row in plan["counts"].values()), 14)
        for row in plan["counts"].values():
            self.assertEqual(
                row["source"], row["archived"] + row["proposed_insert"] + row["evidence_only"]
            )
            self.assertEqual(row["actual_inserted"], 0)

    def test_transient_windows_rename_retries_without_overwrite_or_permission_change(self):
        staging = Path(self.temporary.name) / "staging"
        destination = Path(self.temporary.name) / "committed"
        staging.mkdir()
        (staging / "payload").write_bytes(b"preserved")
        real_rename = os.rename
        denied = PermissionError("synthetic sharing violation")
        denied.winerror = 5
        attempts = []

        def rename(source, target):
            attempts.append(True)
            if len(attempts) < 3:
                raise denied
            return real_rename(source, target)

        with (
            patch("recruitment.legacy_migration.os.rename", side_effect=rename),
            patch("recruitment.legacy_migration.time.sleep") as sleeper,
        ):
            commit_bundle(staging, destination)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleeper.call_count, 2)
        self.assertEqual((destination / "payload").read_bytes(), b"preserved")
        with self.assertRaisesRegex(MigrationIssue, "destination_already_exists"):
            commit_bundle(staging, destination)

    def test_permanent_windows_rename_denial_stops_with_staging_preserved(self):
        staging = Path(self.temporary.name) / "staging"
        destination = Path(self.temporary.name) / "committed"
        staging.mkdir()
        (staging / "payload").write_bytes(b"preserved")
        denied = PermissionError("synthetic permanent denial")
        denied.winerror = 5
        with (
            patch("recruitment.legacy_migration.os.rename", side_effect=denied) as rename,
            patch("recruitment.legacy_migration.time.sleep"),
        ):
            with self.assertRaises(PermissionError):
                commit_bundle(staging, destination)
        self.assertEqual(rename.call_count, 6)
        self.assertFalse(destination.exists())
        self.assertEqual((staging / "payload").read_bytes(), b"preserved")

    def test_original_relationships_unassigned_profile_and_both_applications_preserved(self):
        records = self.fixture.plan()["context"]
        profile = next(r for r in records if r["table"] == "profiles" and r["source_id"] == 1)
        self.assertIsNone(profile["fields"]["user_id"])
        history = [
            r
            for r in records
            if r["table"] == "eligibility_results" and r["fields"]["profile_id"] == 1
        ]
        self.assertEqual(len(history), 4)
        self.assertTrue(all(r["disposition"] == "archived" for r in history))
        self.assertEqual(
            [r["source_id"] for r in history if r["fields"]["result_status"] == "applied"], [1, 2]
        )
        identities = {(r["table"], r["source_id"]) for r in records}
        for record in records:
            for ref in record["relationships"]:
                self.assertIn((ref["table"], ref["source_id"]), identities)

    def test_invalid_urls_and_ages_stay_exact_and_dependencies_are_archived(self):
        rows = {(r["table"], r["source_id"]): r for r in self.fixture.plan()["context"]}
        self.assertEqual(
            rows["notifications", 17]["fields"]["url"], "https://example.org/not-official"
        )
        self.assertEqual(
            (rows["posts", 3]["fields"]["age_min"], rows["posts", 3]["fields"]["age_max"]), (40, 20)
        )
        for identity in (
            ("notifications", 17),
            ("posts", 3),
            ("posts", 4),
            ("eligibility_results", 7),
            ("eligibility_results", 8),
        ):
            self.assertEqual(rows[identity]["disposition"], "archived")
        self.assertEqual(rows["eligibility_results", 7]["fields"]["criteria_hash"], "a" * 64)

    def test_bundle_is_private_sanitized_and_original_source_unchanged(self):
        before = file_sha(self.fixture.source)
        result = archive_only(self.fixture.root, self.fixture.plan())
        self.assertEqual(file_sha(self.fixture.source), before)
        bundle = Path(result["bundle"])
        combined = b"".join(path.read_bytes() for path in bundle.iterdir())
        for secret in (
            b"DO-NOT-ARCHIVE-PASSWORD",
            b"DO-NOT-ARCHIVE-OTP",
            b"DO-NOT-ARCHIVE-RESET",
            b"DO-NOT-ARCHIVE-SESSION",
        ):
            self.assertNotIn(secret, combined)
        archived = [
            json.loads(line) for line in (bundle / "archived.jsonl").read_text().splitlines()
        ]
        for record in (r for r in archived if r["table"] == "user_sessions"):
            self.assertIs(record["fields"]["is_active"], False)
            self.assertNotIn("session_token", record["fields"])
            self.assertIn("session_token", record["redacted_fields"])
        protect(self.fixture.root)  # Real OS permissions, not a mock.

    def test_repeated_archive_is_idempotent_and_does_not_rewrite_files(self):
        plan = self.fixture.plan()
        first = archive_only(self.fixture.root, plan)
        before = {
            p.name: (p.stat().st_mtime_ns, file_sha(p)) for p in Path(first["bundle"]).iterdir()
        }
        self.assertEqual(archive_only(self.fixture.root, plan), first)
        after = {
            p.name: (p.stat().st_mtime_ns, file_sha(p)) for p in Path(first["bundle"]).iterdir()
        }
        self.assertEqual(before, after)

    def test_tampering_is_detected_and_never_repaired_by_overwrite(self):
        plan = self.fixture.plan()
        bundle = Path(archive_only(self.fixture.root, plan)["bundle"])
        path = bundle / "archived.jsonl"
        path.write_bytes(b"tampered")
        with self.assertRaises(MigrationIssue):
            verify_archive(self.fixture.root, plan)
        with self.assertRaises(MigrationIssue):
            archive_only(self.fixture.root, plan)
        self.assertEqual(path.read_bytes(), b"tampered")

    def test_partial_archive_has_no_committed_bundle_and_retry_preserves_source(self):
        plan = self.fixture.plan()
        with patch(
            "recruitment.legacy_migration.os.rename",
            side_effect=RuntimeError("simulated interruption"),
        ):
            with self.assertRaises(RuntimeError):
                archive_only(self.fixture.root, plan)
        self.assertFalse((self.fixture.root / plan["source_sha256"]).exists())
        self.assertFalse((self.fixture.root / ".archive.lock").exists())
        self.assertTrue(archive_only(self.fixture.root, plan)["verified"])
        self.assertEqual(file_sha(self.fixture.source), plan["source_sha256"])

    def test_lock_does_not_get_stolen_or_deleted(self):
        protect(self.fixture.root, create=True)
        lock = self.fixture.root / ".archive.lock"
        lock.write_text("existing operator lock")
        with self.assertRaisesRegex(MigrationIssue, "archive_locked"):
            archive_only(self.fixture.root, self.fixture.plan())
        self.assertEqual(lock.read_text(), "existing operator lock")

    def test_wrong_checksum_and_sidecars_fail_before_archive_creation(self):
        with self.assertRaisesRegex(MigrationIssue, "checksum"):
            read_source(self.fixture.source, "0" * 64)
        Path(str(self.fixture.source) + "-wal").write_bytes(b"unexpected")
        with self.assertRaisesRegex(MigrationIssue, "sidecar"):
            self.fixture.plan()
        self.assertFalse(self.fixture.root.exists())

    def test_unknown_source_columns_and_dangling_relationship_stop(self):
        self.fixture.change("ALTER TABLE users ADD COLUMN future_secret TEXT")
        with self.assertRaisesRegex(MigrationIssue, "unsupported_source_columns"):
            self.fixture.plan()
        # Separate source fixture avoids weakening the schema check to test relationships.
        folder = Path(self.temporary.name) / "second"
        folder.mkdir()
        fixture = SourceFixture(folder)
        fixture.change("UPDATE eligibility_results SET post_id=999 WHERE id=1")
        with self.assertRaisesRegex(MigrationIssue, "missing_parent:eligibility_results:1:post_id"):
            fixture.plan()

    def test_duplicate_logical_source_and_evaluation_pair_fail_closed(self):
        rows, _ = read_source(self.fixture.source, file_sha(self.fixture.source))
        rows["eligibility_results"][99] = dict(rows["eligibility_results"][1], id=99)
        with self.assertRaisesRegex(MigrationIssue, "duplicate_source_evaluation_pair"):
            classify(rows)
        self.fixture.change(
            'UPDATE posts SET post_name="Role 1",notification_id=1,age_min=18,age_max=30 WHERE id=2'
        )
        with self.assertRaisesRegex(MigrationIssue, "duplicate_source_logical_record:posts"):
            self.fixture.plan()

    def test_public_storage_and_packaging_cannot_include_archive(self):
        with self.assertRaises(MigrationIssue):
            check_private_root(Path(settings.STATIC_ROOT) / "private-migration-data")
        with self.assertRaises(MigrationIssue):
            check_private_root(Path(self.temporary.name) / "wrong-name")
        self.assertTrue(is_file_forbidden("config/private-migration-data/context.jsonl"))
        self.assertTrue(is_file_forbidden("CONFIG/PRIVATE-MIGRATION-DATA/context.jsonl"))
        self.assertEqual(
            self.client.get("/private-migration-data/snapshot/context.jsonl").status_code, 404
        )


class PostgresCheckpointTests(TransactionTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.fixture = SourceFixture(self.temporary.name)

    def command(self, **extra):
        output = StringIO()
        call_command(
            "migrate_legacy_sqlite",
            source=self.fixture.source,
            expected_source_sha256=file_sha(self.fixture.source),
            target_database=connection_name(),
            archive_root=self.fixture.root,
            stdout=output,
            **extra,
        )
        return json.loads(output.getvalue())

    def test_dry_run_changes_neither_database_nor_archive_and_logs_no_secrets(self):
        before = read_target(connection_name())
        source_before = file_sha(self.fixture.source)
        report = self.command(dry_run=True)
        self.assertEqual(read_target(connection_name()), before)
        self.assertFalse(self.fixture.root.exists())
        self.assertEqual(file_sha(self.fixture.source), source_before)
        self.assertEqual(report["critical_conflicts"], [])
        self.assertFalse(report["ready_for_import"])
        self.assertNotIn("DO-NOT-ARCHIVE", json.dumps(report))
        self.assertNotIn("source-owner@example.invalid", json.dumps(report))

    def test_archive_only_then_verified_dry_run_write_no_active_records(self):
        before = read_target(connection_name())
        archived = self.command(archive_only=True)
        report = self.command(dry_run=True)
        self.assertTrue(report["archive_verified"])
        self.assertEqual(
            archived["archive"]["manifest_sha256"], report["archive"]["manifest_sha256"]
        )
        self.assertEqual(read_target(connection_name()), before)
        self.assertEqual(UserSession.objects.count(), 0)
        self.assertEqual(User.objects.count(), 0)

    def test_existing_target_data_is_preserved_and_merge_review_required(self):
        user = User.objects.create_user(email="existing-valid@example.invalid", password=None)
        before = read_target(connection_name())
        report = dry_run(self.fixture.plan(), before)
        self.assertTrue(report["critical_conflicts"])
        self.assertTrue(User.objects.filter(pk=user.pk, email=user.email).exists())
        self.assertEqual(read_target(connection_name()), before)
        with self.assertRaises(CommandError):
            self.command(dry_run=True)

    def test_no_execute_mode_and_explicit_target_is_enforced(self):
        with self.assertRaises(CommandError):
            call_command(
                "migrate_legacy_sqlite",
                "--source",
                str(self.fixture.source),
                "--expected-source-sha256",
                file_sha(self.fixture.source),
                "--target-database",
                connection_name(),
                "--archive-root",
                str(self.fixture.root),
                "--execute",
            )
        with self.assertRaisesRegex(MigrationIssue, "target_mismatch"):
            read_target("a-different-database")


def connection_name():
    from django.db import connection

    return connection.settings_dict["NAME"]
