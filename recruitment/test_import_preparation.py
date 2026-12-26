"""Controlled password compatibility and synthetic-only PostgreSQL executor proofs."""

import ast
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password, identify_hasher
from django.db import close_old_connections, connection
from django.db.models import F
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from accounts.hashers import GovMatchLegacyPasswordHasher, prepare_legacy_password
from accounts.models import Profile, User, UserSession
from eligibility.models import EligibilityResult
from recruitment.legacy_import import (
    APPROVED_ARCHIVE,
    APPROVED_CHECKPOINT,
    APPROVED_POLICY,
    PROTECTED_SOURCE,
    execute_approved_import,
    execute_in_test_database,
    prepare_import,
    require_test_executor,
)
from recruitment.legacy_migration import (
    MigrationIssue,
    archive_only,
    file_sha,
    plan_source,
    read_target,
    sha,
)
from recruitment.models import LegacyImportRecord, LegacyImportRun, Notification, Post, Source
from recruitment.test_legacy_migration import SourceFixture


def original_password_functions():
    """Compile ONLY the frozen pure functions; never import FastAPI/database modules."""
    tree = ast.parse((settings.BASE_DIR / "app/security.py").read_text(encoding="utf-8"))
    selected = ast.Module(
        body=[
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in {"hash_password", "verify_password"}
        ],
        type_ignores=[],
    )
    namespace = {"hashlib": hashlib, "os": os, "secrets": secrets}
    exec(compile(selected, "<frozen-password-reference>", "exec"), namespace)
    return namespace["hash_password"], namespace["verify_password"]


class LegacyPasswordTests(SimpleTestCase):
    def test_frozen_oracle_and_django_agree_for_controlled_unicode_password(self):
        original, verify = original_password_functions()
        password = "Controlled Unicode " + chr(0x03A9) + " 789!"
        encoded = original(password)
        wrapped = prepare_legacy_password(encoded)
        self.assertTrue(verify(password, encoded))
        self.assertTrue(check_password(password, wrapped))
        self.assertFalse(check_password("wrong password", wrapped))
        self.assertEqual(identify_hasher(wrapped).algorithm, "gmlegacy")
        self.assertLessEqual(len(wrapped), 128)
        self.assertTrue(wrapped.endswith(encoded))

    def test_invalid_or_unbounded_parameters_do_not_run_pbkdf2(self):
        hasher = GovMatchLegacyPasswordHasher()
        invalid = [
            "gmlegacy$pbkdf2:sha256:999999999999$" + "a" * 32 + "$" + "b" * 64,
            "gmlegacy$pbkdf2:sha1:600000$" + "a" * 32 + "$" + "b" * 64,
            "gmlegacy$malformed",
            "gmlegacy$" + "x" * 10000,
        ]
        with patch("accounts.hashers.hashlib.pbkdf2_hmac") as crypto:
            for value in invalid:
                self.assertFalse(hasher.verify("Controlled password", value))
            self.assertFalse(hasher.verify("x" * 129, "anything"))
            self.assertFalse(hasher.verify("", "anything"))
            crypto.assert_not_called()

    def test_summary_contains_no_salt_or_digest_and_django_default_stays_first(self):
        original, _ = original_password_functions()
        raw = original("Controlled Summaries 234!")
        encoded = prepare_legacy_password(raw)
        summary = json.dumps(GovMatchLegacyPasswordHasher().safe_summary(encoded))
        self.assertTrue(all(part not in summary for part in raw.split("$")[1:]))
        self.assertEqual(
            settings.PASSWORD_HASHERS[0], "django.contrib.auth.hashers.PBKDF2PasswordHasher"
        )


class ApprovedExecutionGateTests(SimpleTestCase):
    def fixture(self):
        operations = [
            {"table": table, "action": "insert"}
            for table, count in {
                "users": 2, "sources": 8, "profiles": 1,
                "notifications": 64, "posts": 107, "eligibility_results": 107,
            }.items()
            for _ in range(count)
        ]
        return {
            "operations": operations, "pdf_operations": [{} for _ in range(31)],
            "source_plan": {"source_sha256": PROTECTED_SOURCE},
            "summary": {
                "source_sha256": PROTECTED_SOURCE, "archive_manifest_sha256": APPROVED_ARCHIVE,
                "policy_sha256": APPROVED_POLICY, "exact_domain_record_count": 289,
                "proposed_insert_count": 289, "matched_reused_count": 0,
                "archived_count": 246, "failures": [], "ledger_tables_missing": [],
                "publication_pending_count": 64, "privilege_grants": 0,
                "target": {"sha256": "reviewed-target"},
            },
        }

    def attempt(self, prepared, **kwargs):
        return execute_approved_import(
            prepared, checkpoint=kwargs.get("checkpoint", APPROVED_CHECKPOINT),
            expected_target_sha256=kwargs.get("target", "reviewed-target"),
            expected_plan_sha256=kwargs.get("plan", sha(prepared["summary"])),
        )

    def test_exact_approved_snapshot_dispatches_only_to_audited_core(self):
        with patch.dict(connection.settings_dict, {"NAME": "govmatch_db", "HOST": "127.0.0.1", "PORT": "5432"}):
            with patch("recruitment.legacy_import._execute_prepared", return_value={"controlled": True}) as core:
                prepared = self.fixture()
                self.assertEqual(self.attempt(prepared), {"controlled": True})
                core.assert_called_once_with(prepared, approved=True)

    def test_changed_counts_archive_policy_destination_or_approval_never_execute(self):
        base = self.fixture()
        with patch.dict(connection.settings_dict, {"NAME": "govmatch_db", "HOST": "127.0.0.1", "PORT": "5432"}):
            with patch("recruitment.legacy_import._execute_prepared") as core:
                for key, value in {
                    "proposed_insert_count": 288, "archived_count": 245,
                    "archive_manifest_sha256": "changed", "policy_sha256": "changed",
                    "failures": [{"code": "conflict"}], "ledger_tables_missing": ["missing"],
                    "publication_pending_count": 63, "privilege_grants": 1,
                    "matched_reused_count": 1, "source_sha256": "changed",
                }.items():
                    prepared = deepcopy(base)
                    prepared["summary"][key] = value
                    with self.assertRaises(MigrationIssue):
                        self.attempt(prepared)
                for kwargs in ({"checkpoint": "wrong"}, {"target": "changed"}, {"plan": "changed"}):
                    with self.assertRaises(MigrationIssue):
                        self.attempt(base, **kwargs)
                with patch.dict(connection.settings_dict, {"NAME": "unrelated_database"}):
                    with self.assertRaises(MigrationIssue):
                        self.attempt(base)
                core.assert_not_called()


class PreparationExecutorTests(TransactionTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.fixture = SourceFixture(self.temporary.name)
        self.password = "Controlled Import Password 294!"
        original, _ = original_password_functions()
        with closing(sqlite3.connect(self.fixture.source)) as db, db:
            for pk in (1, 2):
                db.execute(
                    "UPDATE users SET hashed_password=?,full_name=?,created_at=?,last_login=?,is_verified=1,two_factor_enabled=0,otp_code=NULL,reset_token=NULL,otp_attempts=0,notification_pref_new_jobs=1,notification_pref_profile_updates=1,notification_pref_email=1,notification_pref_deadlines='3d' WHERE id=?",
                    [
                        original(self.password),
                        "Controlled Candidate",
                        "2026-01-01T00:00:00+00:00",
                        "2026-01-02T00:00:00+00:00",
                        pk,
                    ],
                )
            db.execute("UPDATE profiles SET pwd=0,ex_serviceman=0")
            db.execute("UPDATE sources SET robots_ok=1")
            db.execute("UPDATE posts SET needs_review=0")
            db.execute(
                "UPDATE eligibility_results SET result_status='applied',applied_on='2026-01-03T00:00:00+00:00',application_ref='controlled-ref',application_notes='controlled notes' WHERE id=5"
            )
        self.plan = plan_source(self.fixture.source, file_sha(self.fixture.source))
        self.archive = archive_only(self.fixture.root, self.plan)
        self.storage_override = override_settings(
            RECRUITMENT_PDF_ROOT=Path(self.temporary.name) / "django-pdfs"
        )
        self.storage_override.enable()
        self.addCleanup(self.storage_override.disable)

    def prepared(self):
        return prepare_import(self.plan, connection.settings_dict["NAME"], self.archive)

    def test_preparation_is_read_only_validates_every_field_and_owns_every_active_row(self):
        before = read_target(connection.settings_dict["NAME"])
        prepared = self.prepared()
        self.assertEqual(prepared["summary"]["failures"], [])
        self.assertEqual(prepared["summary"]["exact_domain_record_count"], 10)
        self.assertEqual(prepared["summary"]["ledger_tables_missing"], [])
        self.assertEqual(read_target(connection.settings_dict["NAME"]), before)
        self.assertFalse(prepared["summary"]["active_import_authorized"])
        self.assertTrue(
            all(op["source_id"] != 1 for op in prepared["operations"] if op["table"] == "profiles")
        )
        self.assertFalse(
            any(op["table"] in {"alerts", "user_sessions"} for op in prepared["operations"])
        )

    def test_controlled_login_works_and_upgrades_only_the_controlled_password(self):
        prepared = self.prepared()
        execute_in_test_database(prepared)
        candidate = User.objects.get(email="source-owner@example.invalid")
        old = candidate.password
        self.assertTrue(old.startswith("gmlegacy$"))
        self.assertIsNone(authenticate(username=candidate.email, password="wrong password"))
        candidate.refresh_from_db()
        self.assertTrue(secrets.compare_digest(old, candidate.password))
        self.assertIsNotNone(authenticate(username=candidate.email, password=self.password))
        candidate.refresh_from_db()
        self.assertEqual(identify_hasher(candidate.password).algorithm, "pbkdf2_sha256")
        self.assertTrue(candidate.check_password(self.password))
        self.assertEqual(UserSession.objects.count(), 0)  # authenticate does not sign in.

    def test_publication_permissions_and_archived_record_isolation(self):
        execute_in_test_database(self.prepared())
        self.assertEqual(Notification.objects.exclude(review_state="pending").count(), 0)
        self.assertEqual(Source.objects.filter(enabled=True).count(), 0)
        self.assertEqual(User.objects.filter(is_staff=True).count(), 0)
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 0)
        user = User.objects.get(role="admin")
        self.assertFalse(admin.site.has_permission(type("Request", (), {"user": user})()))
        self.assertFalse(Profile.objects.filter(user__isnull=True).exists())
        self.assertFalse(Notification.objects.filter(pk=17).exists())
        self.assertFalse(Post.objects.filter(age_min__gt=F("age_max")).exists())
        self.assertEqual(self.client.get("/notifications/json").json()["count"], 0)
        self.assertEqual(
            self.client.get("/private-migration-data/anything/context.jsonl").status_code, 404
        )

    def test_historical_verdicts_hashes_application_dates_notes_are_not_recalculated(self):
        with patch(
            "eligibility.services.evaluate_for_user",
            side_effect=AssertionError("must not evaluate"),
        ):
            execute_in_test_database(self.prepared())
        result = EligibilityResult.objects.get(pk=5)
        self.assertEqual(result.verdict, "check")
        self.assertEqual(result.criteria_hash, "a" * 64)
        self.assertEqual(result.application_ref, "controlled-ref")
        self.assertEqual(result.application_notes, "controlled notes")
        self.assertEqual(result.result_status, "applied")
        self.assertEqual(result.applied_on.date().isoformat(), "2026-01-03")
        self.assertEqual(result.checks, [])
        self.assertEqual(result.input_hash, "")

    def test_whole_transaction_rollback_and_retry(self):
        prepared = self.prepared()
        before = read_target(connection.settings_dict["NAME"])
        with self.assertRaisesRegex(MigrationIssue, "controlled_interruption"):
            execute_in_test_database(prepared, fail_after=3)
        self.assertEqual(read_target(connection.settings_dict["NAME"]), before)
        self.assertEqual(LegacyImportRun.objects.count(), 0)
        self.assertEqual(LegacyImportRecord.objects.count(), 0)
        self.assertEqual(execute_in_test_database(prepared)["counts"]["inserted"], 10)

    def test_idempotent_replay_preserves_post_import_user_application_changes(self):
        prepared = self.prepared()
        execute_in_test_database(prepared)
        result = EligibilityResult.objects.get(pk=5)
        result.application_notes = "Candidate updated after import"
        result.save(update_fields=["application_notes"])
        candidate = User.objects.get(email="source-owner@example.invalid")
        self.assertTrue(candidate.check_password(self.password))  # controlled password upgrade
        before = read_target(connection.settings_dict["NAME"])
        self.assertEqual(execute_in_test_database(prepared)["state"], "already_complete")
        self.assertEqual(read_target(connection.settings_dict["NAME"]), before)
        self.assertEqual(LegacyImportRecord.objects.count(), 25)
        resumed = self.prepared()
        self.assertEqual(resumed["summary"]["failures"], [])
        self.assertEqual(resumed["summary"]["proposed_insert_count"], 0)
        self.assertEqual(resumed["summary"]["matched_reused_count"], 10)
        self.assertEqual(execute_in_test_database(resumed)["state"], "already_complete")
        self.assertEqual(read_target(connection.settings_dict["NAME"]), before)

    def test_missing_imported_record_and_changed_ownership_stop_retry(self):
        prepared = self.prepared()
        execute_in_test_database(prepared)
        entry = LegacyImportRecord.objects.get(source_table="users", source_id="1")
        original_id = entry.target_id
        entry.target_id = 999
        entry.save(update_fields=["target_id"])
        with self.assertRaisesRegex(MigrationIssue, "ledger_integrity_failed"):
            execute_in_test_database(prepared)
        entry.target_id = original_id
        entry.save(update_fields=["target_id"])
        profile = Profile.objects.get(pk=2)
        profile.user_id = 1
        profile.save(update_fields=["user"])
        with self.assertRaisesRegex(MigrationIssue, "ownership_changed"):
            execute_in_test_database(prepared)
        profile.user_id = 2
        profile.save(update_fields=["user"])
        Post.objects.filter(pk=2).delete()
        with self.assertRaisesRegex(MigrationIssue, "target_missing"):
            execute_in_test_database(prepared)

    def test_existing_unrelated_ids_are_mapped_without_overwriting(self):
        existing = User.objects.create_user(id=1, email="unrelated@example.invalid", password=None)
        prepared = self.prepared()
        self.assertEqual(prepared["summary"]["failures"], [])
        op = next(
            o for o in prepared["operations"] if o["table"] == "users" and o["source_id"] == 1
        )
        self.assertNotEqual(op["target_id"], 1)
        execute_in_test_database(prepared)
        existing.refresh_from_db()
        self.assertEqual(existing.email, "unrelated@example.invalid")
        self.assertFalse(existing.is_staff)

    def test_existing_equivalent_logical_record_is_reused_even_with_different_pk(self):
        first = self.prepared()
        op = next(o for o in first["operations"] if o["table"] == "users" and o["source_id"] == 1)
        User.objects.create(id=91, **op["payload"])
        prepared = self.prepared()
        reused = next(
            o for o in prepared["operations"] if o["table"] == "users" and o["source_id"] == 1
        )
        self.assertEqual((reused["action"], reused["target_id"]), ("reuse", 91))
        self.assertEqual(execute_in_test_database(prepared)["counts"]["reused"], 1)

    def test_conflicting_logical_account_reports_source_id_without_sensitive_values(self):
        User.objects.create_user(email="source-owner@example.invalid", password=None)
        summary = self.prepared()["summary"]
        self.assertTrue(
            any(r["table"] == "users" and r["source_id"] == 2 for r in summary["failures"])
        )
        output = json.dumps(summary)
        for row in self.plan["rows"]["users"].values():
            self.assertTrue(row["hashed_password"] not in output)
        self.assertTrue("source-owner@example.invalid" not in output)

    def test_target_change_after_dry_run_aborts_without_touching_existing_row(self):
        prepared = self.prepared()
        user = User.objects.create_user(email="after-plan@example.invalid", password=None)
        with self.assertRaisesRegex(MigrationIssue, "target_changed_since_dry_run"):
            execute_in_test_database(prepared)
        self.assertTrue(User.objects.filter(pk=user.pk, email=user.email).exists())
        self.assertEqual(LegacyImportRun.objects.count(), 0)

    def test_real_source_and_application_database_are_unconditionally_refused(self):
        prepared = self.prepared()
        prepared["summary"]["source_sha256"] = PROTECTED_SOURCE
        with self.assertRaisesRegex(MigrationIssue, "not_authorized"):
            execute_in_test_database(prepared)
        prepared["summary"]["source_sha256"] = self.plan["source_sha256"]
        with patch.dict(connection.settings_dict, {"NAME": "govmatch_db"}):
            with self.assertRaisesRegex(MigrationIssue, "not_authorized"):
                require_test_executor(prepared)
        self.assertEqual(User.objects.count(), 0)

    def test_explicit_identifiers_do_not_break_subsequent_sequence_allocations(self):
        execute_in_test_database(self.prepared())
        user = User.objects.create_user(email="later@example.invalid", password=None)
        self.assertGreater(user.pk, 2)

    def test_concurrent_replays_commit_one_ledger_and_no_duplicates(self):
        prepared = self.prepared()

        def worker(_):
            close_old_connections()
            try:
                return execute_in_test_database(prepared)["state"]
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            states = list(pool.map(worker, range(2)))
        self.assertEqual(sorted(states), ["already_complete", "complete"])
        self.assertEqual(LegacyImportRun.objects.count(), 1)
        self.assertEqual(LegacyImportRecord.objects.count(), 25)
        self.assertEqual(User.objects.count(), 2)

    def test_preparation_does_not_copy_pdfs_or_modify_source_archive(self):
        before_source = file_sha(self.fixture.source)
        before = {
            p.name: (file_sha(p), p.stat().st_mtime_ns)
            for p in Path(self.archive["bundle"]).iterdir()
        }
        prepared = self.prepared()
        self.assertEqual(prepared["summary"]["pdfs"], [])
        self.assertEqual(file_sha(self.fixture.source), before_source)
        self.assertEqual(
            {
                p.name: (file_sha(p), p.stat().st_mtime_ns)
                for p in Path(self.archive["bundle"]).iterdir()
            },
            before,
        )

    def with_pdf(self):
        import pymupdf

        root = Path(self.temporary.name) / "data/pdfs"
        root.mkdir(parents=True)
        path = root / "controlled.pdf"
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Controlled migration PDF")
            document.save(path)
        with closing(sqlite3.connect(self.fixture.source)) as db, db:
            db.execute("UPDATE notifications SET pdf_path='data/pdfs/controlled.pdf' WHERE id=1")
        self.plan = plan_source(self.fixture.source, file_sha(self.fixture.source))
        self.archive = archive_only(self.fixture.root, self.plan)
        return path

    def test_pdf_plan_is_read_only_copy_and_replay_are_integrity_preserving(self):
        source = self.with_pdf()
        digest = file_sha(source)
        prepared = self.prepared()
        self.assertEqual(prepared["summary"]["failures"], [])
        destination = Path(prepared["pdf_operations"][0]["destination"])
        self.assertFalse(destination.exists())
        execute_in_test_database(prepared)
        self.assertEqual(file_sha(destination), digest)
        self.assertEqual(file_sha(source), digest)
        before = destination.stat().st_mtime_ns
        self.assertEqual(execute_in_test_database(prepared)["state"], "already_complete")
        self.assertEqual(destination.stat().st_mtime_ns, before)

    def test_pdf_conflict_or_source_change_fails_without_overwriting(self):
        source = self.with_pdf()
        prepared = self.prepared()
        destination = Path(prepared["pdf_operations"][0]["destination"])
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b"unrelated existing file")
        with self.assertRaisesRegex(MigrationIssue, "pdf_destination_conflict"):
            execute_in_test_database(prepared)
        self.assertEqual(destination.read_bytes(), b"unrelated existing file")
        self.assertEqual(User.objects.count(), 0)
        self.assertTrue(self.prepared()["summary"]["failures"])
        # A changed source after a previously valid dry run also rolls back all data.
        source.write_bytes(b"controlled changed source")
        with self.assertRaisesRegex(MigrationIssue, "pdf_changed_since_preparation"):
            execute_in_test_database(prepared)
        self.assertEqual(User.objects.count(), 0)

    def test_failed_database_transaction_leaves_only_verified_private_pdf_for_retry(self):
        source = self.with_pdf()
        prepared = self.prepared()
        with self.assertRaisesRegex(MigrationIssue, "controlled_interruption"):
            execute_in_test_database(prepared, fail_after=2)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(LegacyImportRun.objects.count(), 0)
        destination = Path(prepared["pdf_operations"][0]["destination"])
        self.assertEqual(file_sha(destination), file_sha(source))
        self.assertEqual(execute_in_test_database(prepared)["counts"]["pdfs_reused"], 1)
