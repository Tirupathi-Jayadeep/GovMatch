"""Typed preparation and the checkpoint-pinned, explicitly approved executor."""

from contextlib import closing
from datetime import date, datetime, timezone as utc_timezone
import hashlib
import os
from pathlib import Path
import re
import uuid

import psycopg2
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone

from accounts.hashers import prepare_legacy_password
from recruitment.legacy_migration import (
    MigrationIssue,
    RELATIONS,
    canonical,
    file_sha,
    read_target,
    sha,
)
from recruitment.models import LegacyImportRecord, LegacyImportRun

PROTECTED_SOURCE = "dd2d5a98a8a83058338b8ff43e82c63758a7092e78c930aa026eecfa01a7af40"
APPROVED_CHECKPOINT = "3ed9fb5fd3ae506a5bd11d413337c24c798463de"
APPROVED_ARCHIVE = "261283d94f9aa8f7b948602051b6464b93c1c803c4997cc26709d187ec8f6019"
APPROVED_POLICY = "9e7c694f677deb0cbf9347e9176fd864b372ff1c00cdc2013152ab42a71cd733"
POLICY = {
    "version": "phase10-preparation-v1",
    "staff": False,
    "superuser": False,
    "groups": [],
    "publication": "pending",
    "sources_enabled": False,
    "password": "gmlegacy-wrapper-upgrade-on-success",
    "sessions": "archive-only",
    "historical_evaluation": "verbatim-no-recalculation",
}
ORDER = ("users", "sources", "profiles", "notifications", "posts", "eligibility_results")
MODELS = {
    "users": "accounts.User",
    "sources": "recruitment.Source",
    "profiles": "accounts.Profile",
    "notifications": "recruitment.Notification",
    "posts": "recruitment.Post",
    "eligibility_results": "eligibility.EligibilityResult",
}
IDENTITIES = {
    "users": ("email",),
    "sources": ("name",),
    "profiles": ("user_id", "profile_name"),
    "notifications": ("source_id", "url", "title", "published_on"),
    "posts": ("notification_id", "post_name", "criteria_hash"),
    "eligibility_results": ("profile_id", "post_id"),
}


def ledger_digest(records):
    fields = (
        "source_table",
        "source_id",
        "disposition",
        "target_model",
        "target_id",
        "record_sha256",
    )
    values = [
        {
            field: record[field] if isinstance(record, dict) else getattr(record, field)
            for field in fields
        }
        for record in records
    ]
    return sha(sorted(values, key=lambda value: (value["source_table"], value["source_id"])))


def timestamp(value, *, optional=True):
    if value is None:
        if optional:
            return None
        raise ValueError("required_timestamp_missing")
    result = datetime.fromisoformat(value)
    # Frozen producers use datetime.now(timezone.utc); SQLite drops the offset.
    return (
        result.replace(tzinfo=utc_timezone.utc)
        if result.tzinfo is None
        else result.astimezone(utc_timezone.utc)
    )


def boolean(value):
    if value not in (0, 1, False, True):
        raise ValueError("invalid_boolean")
    return bool(value)


def payload_for(table, row, snapshot, mapped):
    values = dict(row)
    values.pop("id")
    for field, parent in RELATIONS.get(table, {}).items():
        if row[field] is not None:
            values[field] = mapped[parent, row[field]]
    if table == "users":
        if row["otp_code"] or row["reset_token"]:
            raise ValueError("temporary_authentication_requires_review")
        values.pop("hashed_password")
        values["password"] = prepare_legacy_password(row["hashed_password"])
        values["date_joined"] = timestamp(values.pop("created_at"), optional=False)
        values["last_login"] = timestamp(values["last_login"])
        values["email"] = values["email"].strip().lower()
        values["full_name"] = values["full_name"] or ""
        values["username"] = f"legacy_{snapshot[:12]}_{row['id']}"
        for field in (
            "is_verified",
            "two_factor_enabled",
            "notification_pref_new_jobs",
            "notification_pref_profile_updates",
            "notification_pref_email",
        ):
            values[field] = boolean(values[field])
        values.update(
            is_active=True,
            is_staff=False,
            is_superuser=False,
            otp_code=None,
            otp_purpose=None,
            otp_target=None,
            otp_expires_at=None,
            otp_last_sent_at=None,
            otp_attempts=0,
            reset_token=None,
            reset_token_expires_at=None,
        )
    elif table == "sources":
        values["last_checked"] = timestamp(values["last_checked"])
        values["robots_ok"] = boolean(values["robots_ok"])
        values.update(code=None, enabled=False, last_ingestion_status="", last_ingestion_error="")
    elif table == "profiles":
        if values["user_id"] is None:
            raise ValueError("unowned_profile_in_active_plan")
        values["dob"] = date.fromisoformat(values["dob"])
        for field in ("pwd", "ex_serviceman", "is_active"):
            values[field] = boolean(values[field])
    elif table == "notifications":
        for field in ("published_on", "last_date", "age_cutoff_date"):
            values[field] = date.fromisoformat(values[field]) if values[field] else None
        values["last_verified"] = timestamp(values["last_verified"])
        # Source path is replaced only in the proposed target payload; no file is copied.
        original = values["pdf_path"]
        values["pdf_path"] = None
        if original:
            relative = Path(original.replace("\\", "/")).as_posix()
            marker = "data/pdfs/"
            if marker not in relative:
                raise ValueError("unsupported_pdf_reference")
            relative = relative.split(marker, 1)[1]
            values["pdf_path"] = f"legacy/{snapshot}/{relative}"
        values.update(
            review_state="pending",
            is_current=True,
            supersedes_id=None,
            ingestion_key=sha(["legacy", snapshot, row["id"]]),
            content_hash=hashlib.sha256(row["raw_text"].encode("utf-8")).hexdigest()
            if row["raw_text"]
            else "",
        )
    elif table == "posts":
        values["needs_review"] = boolean(values["needs_review"])
    elif table == "eligibility_results":
        values["checked_on"] = timestamp(values["checked_on"], optional=False)
        values["last_verified"] = timestamp(values["last_verified"])
        values["applied_on"] = timestamp(values["applied_on"])
        values.update(checks=[], input_hash="", notification_seen_hash="")
    return values


def target_rows():
    result = {}
    with closing(psycopg2.connect(**connection.get_connection_params())) as raw:
        raw.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with raw.cursor() as cursor:
            cursor.execute("SET LOCAL TIME ZONE 'UTC'")
            cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
            tables = {r[0] for r in cursor.fetchall()}
            for label in [
                *MODELS.values(),
                LegacyImportRun._meta.label,
                LegacyImportRecord._meta.label,
            ]:
                model = apps.get_model(label)
                if model._meta.db_table not in tables:
                    result[label] = []
                    continue
                cursor.execute("SELECT * FROM " + connection.ops.quote_name(model._meta.db_table))
                columns = [column.name for column in cursor.description]
                rows = []
                while batch := cursor.fetchmany(200):
                    rows.extend(dict(zip(columns, row)) for row in batch)
                    if len(rows) > 100_000:
                        raise MigrationIssue("target_exceeds_reviewed_graph_limit")
                result[label] = rows
    return result, tables


def equivalent(existing, payload):
    return all(
        canonical(existing.get(field)) == canonical(value) for field, value in payload.items()
    )


def prepare_import(plan, target_database, archive):
    before = read_target(target_database)
    existing, tables = target_rows()
    mapped, operations, failures = {}, [], []
    completed = [
        r
        for r in existing[LegacyImportRun._meta.label]
        if r["source_sha256"] == plan["source_sha256"]
    ]
    previous = {}
    if completed:
        if (
            len(completed) != 1
            or completed[0]["state"] != "complete"
            or completed[0]["policy_sha256"] != sha(POLICY)
            or completed[0]["archive_sha256"] != archive["manifest_sha256"]
        ):
            raise MigrationIssue("import_checkpoint_conflict")
        previous = {
            (r["source_table"], r["source_id"]): r
            for r in existing[LegacyImportRecord._meta.label]
            if r["run_id"] == completed[0]["id"]
        }
        if len(previous) != len(plan["context"]):
            raise MigrationIssue("incomplete_import_ledger")
        if ledger_digest(list(previous.values())) != completed[0]["counts"].get("ledger_sha256"):
            raise MigrationIssue("import_ledger_integrity_failed")
    normal = {
        (record["table"], record["source_id"])
        for record in plan["context"]
        if record["disposition"] == "proposed_active"
    }
    for table in ORDER:
        model = apps.get_model(MODELS[table])
        occupied = {r["id"] for r in existing[MODELS[table]]}
        logical_source = set()
        for source_id, row in plan["rows"][table].items():
            if (table, source_id) not in normal:
                continue
            try:
                payload = payload_for(table, row, plan["source_sha256"], mapped)
                instance = model(**payload)
                instance.full_clean(
                    exclude=[f.name for f in model._meta.concrete_fields if f.is_relation] + ["id"],
                    validate_unique=False,
                    validate_constraints=False,
                )
                payload = {field: getattr(instance, field) for field in payload}
                identity = tuple(canonical(payload[field]) for field in IDENTITIES[table])
                if identity in logical_source:
                    raise ValueError("ambiguous_source_logical_identity")
                logical_source.add(identity)

                def identity_value(field, value):
                    return (
                        value.strip().casefold()
                        if (table, field) in {("users", "email"), ("sources", "name")}
                        and isinstance(value, str)
                        else value
                    )

                candidates = [
                    r
                    for r in existing[MODELS[table]]
                    if all(
                        canonical(identity_value(field, r.get(field)))
                        == canonical(identity_value(field, payload[field]))
                        for field in IDENTITIES[table]
                    )
                ]
                ledger = previous.get((table, str(source_id)))
                if ledger:
                    preserved = [
                        r for r in existing[MODELS[table]] if r["id"] == ledger["target_id"]
                    ]
                    if (
                        len(preserved) != 1
                        or ledger["target_model"] != MODELS[table]
                        or ledger["record_sha256"] != sha(payload)
                    ):
                        raise ValueError("imported_target_requires_review")
                    if any(
                        preserved[0][field] != payload[field] for field in RELATIONS.get(table, {})
                    ):
                        raise ValueError("imported_ownership_requires_review")
                    target_id, action = ledger["target_id"], "reuse_imported"
                elif completed:
                    raise ValueError("imported_target_requires_review")
                elif candidates:
                    if len(candidates) != 1 or not equivalent(candidates[0], payload):
                        raise ValueError("existing_logical_record_requires_review")
                    target_id, action = candidates[0]["id"], "reuse"
                else:
                    target_id = (
                        source_id if source_id not in occupied else max(occupied, default=0) + 1
                    )
                    action = "insert"
                if table == "users":
                    for old_user in existing[MODELS[table]]:
                        if old_user["id"] != target_id and (
                            old_user["username"] == payload["username"]
                            or (
                                payload.get("google_sub")
                                and old_user.get("google_sub") == payload["google_sub"]
                            )
                        ):
                            raise ValueError("existing_logical_record_requires_review")
                    if payload.get("google_sub") and any(
                        op["table"] == "users"
                        and op["payload"].get("google_sub") == payload["google_sub"]
                        for op in operations
                    ):
                        raise ValueError("ambiguous_source_logical_identity")
                occupied.add(target_id)
                mapped[table, source_id] = target_id
                operations.append(
                    {
                        "table": table,
                        "source_id": source_id,
                        "model": MODELS[table],
                        "target_id": target_id,
                        "action": action,
                        "payload": payload,
                        "record_sha256": sha(payload),
                    }
                )
            except (ValueError, TypeError, KeyError, ValidationError) as exc:
                safe_codes = {
                    "unsupported_legacy_password_format",
                    "required_timestamp_missing",
                    "invalid_boolean",
                    "temporary_authentication_requires_review",
                    "unowned_profile_in_active_plan",
                    "unsupported_pdf_reference",
                    "ambiguous_source_logical_identity",
                    "existing_logical_record_requires_review",
                    "imported_target_requires_review",
                    "imported_ownership_requires_review",
                }
                codes = (
                    sorted(exc.message_dict)
                    if isinstance(exc, ValidationError) and hasattr(exc, "message_dict")
                    else [str(exc) if str(exc) in safe_codes else "invalid_field_value"]
                )
                # Only our fixed ValueError codes or field names are reported, not model values.
                failures.append(
                    {
                        "table": table,
                        "source_id": source_id,
                        "code": "record_preparation_failed",
                        "fields_or_codes": codes,
                    }
                )
    pdfs, pdf_operations = [], []
    storage = Path(settings.RECRUITMENT_PDF_ROOT).resolve()
    original_storage = (Path(plan["source_root"]) / "data/pdfs").resolve()
    unsafe_storage = storage.is_relative_to(original_storage) or original_storage.is_relative_to(
        storage
    )
    for original in plan["pdfs"]:
        relative = original["path"].split("data/pdfs/", 1)[1]
        destination = (
            Path(settings.RECRUITMENT_PDF_ROOT).resolve()
            / "legacy"
            / plan["source_sha256"]
            / relative
        )
        state = "copy_after_approval"
        if (
            unsafe_storage
            or destination.is_symlink()
            or any(
                p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction())
                for p in (destination.parent, *destination.parents)
                if p.is_relative_to(storage)
            )
        ):
            state = "conflict"
            failures.append(
                {"code": "unsafe_pdf_destination", "notification_ids": original["notification_ids"]}
            )
        if destination.exists():
            state = (
                "reuse_identical_file"
                if destination.is_file() and file_sha(destination) == original["sha256"]
                else "conflict"
            )
            if state == "conflict":
                failures.append(
                    {
                        "code": "pdf_destination_conflict",
                        "notification_ids": original["notification_ids"],
                    }
                )
        pdfs.append(
            {
                "source_relative_path": original["path"],
                "target_relative_path": destination.relative_to(
                    Path(settings.RECRUITMENT_PDF_ROOT).resolve()
                ).as_posix(),
                "sha256": original["sha256"],
                "state": state,
            }
        )
        pdf_operations.append(
            {
                "source": str(Path(plan["source_root"]) / original["path"]),
                "destination": str(destination),
                "sha256": original["sha256"],
                "state": state,
            }
        )
    if read_target(target_database) != before:
        raise MigrationIssue("target_changed_during_preparation")
    schema_missing = [
        m._meta.db_table
        for m in (LegacyImportRun, LegacyImportRecord)
        if m._meta.db_table not in tables
    ]
    summary = {
        "source_sha256": plan["source_sha256"],
        "policy": POLICY,
        "policy_sha256": sha(POLICY),
        "archive_manifest_sha256": archive["manifest_sha256"],
        "target": before,
        "exact_domain_record_count": len(operations),
        "proposed_insert_count": sum(o["action"] == "insert" for o in operations),
        "matched_reused_count": sum(o["action"].startswith("reuse") for o in operations),
        "archived_count": sum(r["archived"] for r in plan["counts"].values()),
        "failures": failures,
        "password_reset_required_source_ids": [
            r["source_id"] for r in failures if r.get("table") == "users"
        ],
        "ledger_tables_missing": schema_missing,
        "schema_applied": not schema_missing,
        "password_policy": "bounded-600000-PBKDF2-wrapper-no-reset-upgrade-on-success",
        "publication_pending_count": sum(o["table"] == "notifications" for o in operations),
        "privilege_grants": 0,
        "pdfs": pdfs,
        "mapping": [{k: v for k, v in op.items() if k != "payload"} for op in operations],
        "active_import_authorized": False,
        "ready_for_import": False,
        "executor_scope": "synthetic-test-database-only; protected source always refused",
    }
    return {
        "summary": summary,
        "operations": operations,
        "source_plan": plan,
        "archive": archive,
        "pdf_operations": pdf_operations,
    }


def copy_test_pdfs(prepared):
    """Keep the synthetic copier's original fence independent of live approval."""
    require_test_executor(prepared)
    return _copy_pdfs(prepared)


def _copy_pdfs(prepared):
    """Called only after either the synthetic or approved execution gate."""
    counts = {"pdfs_created": 0, "pdfs_reused": 0}
    for item in prepared["pdf_operations"]:
        source, destination = Path(item["source"]), Path(item["destination"])
        storage = Path(settings.RECRUITMENT_PDF_ROOT).resolve()
        if (
            not destination.resolve().is_relative_to(storage)
            or destination.is_symlink()
            or any(
                p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction())
                for p in destination.parents
                if p.is_relative_to(storage)
            )
        ):
            raise MigrationIssue("unsafe_pdf_destination")
        if item["state"] == "conflict" or file_sha(source) != item["sha256"]:
            raise MigrationIssue("pdf_changed_since_preparation")
        if destination.exists():
            if destination.is_file() and file_sha(destination) == item["sha256"]:
                counts["pdfs_reused"] += 1
                continue
            raise MigrationIssue("pdf_destination_conflict")
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = destination.parent / (".copy-" + uuid.uuid4().hex + ".tmp")
        descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as outgoing, source.open("rb") as incoming:
            while block := incoming.read(1024 * 1024):
                outgoing.write(block)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        if file_sha(temporary) != item["sha256"] or file_sha(source) != item["sha256"]:
            raise MigrationIssue("pdf_copy_integrity_failed")
        os.link(temporary, destination)  # Fails if another file exists; never replaces it.
        temporary.unlink()
        counts["pdfs_created"] += 1
    return counts


def require_test_executor(prepared):
    name = connection.settings_dict["NAME"]
    if (
        not re.fullmatch(r"govmatch_verify_[0-9a-f]{32}", name)
        or os.environ.get("GOVMATCH_FRESH_TEST_DB") != name
        or prepared["summary"]["source_sha256"] == PROTECTED_SOURCE
        or prepared["source_plan"]["source_sha256"] == PROTECTED_SOURCE
    ):
        raise MigrationIssue("active_import_not_authorized")


def audit_completed_run(run, prepared):
    records = list(run.records.all())
    if ledger_digest(records) != run.counts.get("ledger_sha256"):
        raise MigrationIssue("import_ledger_integrity_failed")
    entries = {(r.source_table, r.source_id): r for r in records}
    if len(entries) != len(prepared["source_plan"]["context"]):
        raise MigrationIssue("incomplete_import_ledger")
    for op in prepared["operations"]:
        record = entries.get((op["table"], str(op["source_id"])))
        if not record or record.target_model != op["model"] or record.target_id != op["target_id"]:
            raise MigrationIssue("import_ledger_mapping_changed")
        obj = apps.get_model(record.target_model).objects.filter(pk=record.target_id).first()
        if obj is None:
            raise MigrationIssue("imported_target_missing")
        for field in RELATIONS.get(op["table"], {}):
            if getattr(obj, field) != op["payload"][field]:
                raise MigrationIssue("imported_ownership_changed")
    return {"state": "already_complete", "counts": run.counts}


def execute_in_test_database(prepared, *, fail_after=None):
    """Exercise real PostgreSQL transactions using controlled fixtures ONLY.

    This entry point rejects the protected source even in a test database.
    Approved real execution uses a separate checkpoint-pinned gate to the same core.
    """
    require_test_executor(prepared)
    return _execute_prepared(prepared, fail_after=fail_after)


def require_approved_executor(prepared):
    summary = prepared["summary"]
    expected = {
        "users": 2, "sources": 8, "profiles": 1, "notifications": 64,
        "posts": 107, "eligibility_results": 107,
    }
    actual = {table: sum(o["table"] == table for o in prepared["operations"]) for table in ORDER}
    if (
        connection.vendor != "postgresql"
        or connection.settings_dict["NAME"] != "govmatch_db"
        or str(connection.settings_dict["HOST"]) != "127.0.0.1"
        or str(connection.settings_dict["PORT"]) != "5432"
        or summary["source_sha256"] != PROTECTED_SOURCE
        or prepared["source_plan"]["source_sha256"] != PROTECTED_SOURCE
        or summary["archive_manifest_sha256"] != APPROVED_ARCHIVE
        or summary["policy_sha256"] != APPROVED_POLICY
        or sha(POLICY) != APPROVED_POLICY
        or actual != expected
        or summary["exact_domain_record_count"] != 289
        or summary["proposed_insert_count"] != 289
        or summary["matched_reused_count"] != 0
        or summary["archived_count"] != 246
        or summary["failures"]
        or summary["ledger_tables_missing"]
        or len(prepared["pdf_operations"]) != 31
        or summary["publication_pending_count"] != 64
        or summary["privilege_grants"] != 0
        or any(o["action"] != "insert" for o in prepared["operations"])
    ):
        raise MigrationIssue("approved_import_prerequisite_mismatch")


def execute_approved_import(prepared, *, checkpoint, expected_target_sha256, expected_plan_sha256):
    """One operator-approved attempt; no automatic retries or real-source test bypass."""
    if (
        checkpoint != APPROVED_CHECKPOINT
        or prepared["summary"]["target"]["sha256"] != expected_target_sha256
        or sha(prepared["summary"]) != expected_plan_sha256
    ):
        raise MigrationIssue("approved_import_checkpoint_mismatch")
    require_approved_executor(prepared)
    return _execute_prepared(prepared, approved=True)


@transaction.atomic
def _execute_prepared(prepared, *, fail_after=None, approved=False):
    if approved:
        require_approved_executor(prepared)
    else:
        require_test_executor(prepared)
    summary = prepared["summary"]
    if summary["failures"]:
        raise MigrationIssue("unresolved_preparation_failures")
    if (
        summary["source_sha256"] != prepared["source_plan"]["source_sha256"]
        or summary["policy_sha256"] != sha(POLICY)
        or [{k: v for k, v in op.items() if k != "payload"} for op in prepared["operations"]]
        != summary["mapping"]
        or any(sha(op["payload"]) != op["record_sha256"] for op in prepared["operations"])
    ):
        raise MigrationIssue("prepared_operations_changed")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [int(summary["source_sha256"][:15], 16)])
    old = LegacyImportRun.objects.filter(source_sha256=summary["source_sha256"]).first()
    if old:
        if (
            old.policy_sha256 != summary["policy_sha256"]
            or old.archive_sha256 != summary["archive_manifest_sha256"]
            or old.state != "complete"
        ):
            raise MigrationIssue("import_checkpoint_conflict")
        return audit_completed_run(old, prepared)
    with connection.cursor() as cursor:
        names = [apps.get_model(MODELS[t])._meta.db_table for t in ORDER]
        cursor.execute(
            "LOCK TABLE "
            + ",".join(connection.ops.quote_name(n) for n in names)
            + " IN SHARE ROW EXCLUSIVE MODE"
        )
    if read_target(summary["target"]["database"]) != summary["target"]:
        raise MigrationIssue("target_changed_since_dry_run")
    run = LegacyImportRun.objects.create(
        source_sha256=summary["source_sha256"],
        policy_sha256=summary["policy_sha256"],
        archive_sha256=summary["archive_manifest_sha256"],
    )
    counts = {"inserted": 0, "reused": 0, "archived": summary["archived_count"]}
    counts.update(_copy_pdfs(prepared))
    operation_map = {(o["table"], o["source_id"]): o for o in prepared["operations"]}
    for op in prepared["operations"]:
        model = apps.get_model(op["model"])
        if op["action"] == "insert":
            try:
                with transaction.atomic():
                    model.objects.create(id=op["target_id"], **op["payload"])
            except Exception:
                raise MigrationIssue(
                    f"record_write_failed:{op['table']}:{op['source_id']}"
                ) from None
            counts["inserted"] += 1
        else:
            obj = model.objects.filter(pk=op["target_id"]).values().first()
            if obj is None or not equivalent(obj, op["payload"]):
                raise MigrationIssue(f"reused_record_changed:{op['table']}:{op['source_id']}")
            counts["reused"] += 1
        if fail_after is not None and counts["inserted"] + counts["reused"] == fail_after:
            raise MigrationIssue("controlled_interruption")
    entries = []
    for record in prepared["source_plan"]["context"]:
        op = operation_map.get((record["table"], record["source_id"]))
        entries.append(
            LegacyImportRecord(
                run=run,
                source_table=record["table"],
                source_id=str(record["source_id"]),
                disposition=("inserted" if op["action"] == "insert" else "reused")
                if op
                else record["disposition"],
                target_model=op["model"] if op else "",
                target_id=op["target_id"] if op else None,
                record_sha256=op["record_sha256"] if op else sha(record),
            )
        )
    LegacyImportRecord.objects.bulk_create(entries, batch_size=200)
    counts["ledger_sha256"] = ledger_digest(entries)
    with connection.cursor() as cursor:
        for table in ORDER:
            name = apps.get_model(MODELS[table])._meta.db_table
            cursor.execute("SELECT pg_get_serial_sequence(%s, 'id')", [name])
            sequence = cursor.fetchone()[0]
            if sequence:
                cursor.execute(
                    "SELECT last_value,is_called FROM "
                    + ".".join(connection.ops.quote_name(part) for part in sequence.split("."))
                )
                previous, called = cursor.fetchone()
                cursor.execute("SELECT MAX(id) FROM " + connection.ops.quote_name(name))
                maximum = cursor.fetchone()[0]
                if maximum is not None:
                    cursor.execute(
                        "SELECT setval(%s,%s,%s)",
                        [sequence, max(previous, maximum), called or maximum > 0],
                    )
    run.state, run.completed_at, run.counts = "complete", timezone.now(), counts
    run.save(update_fields=["state", "completed_at", "counts"])
    return {"state": "complete", "counts": counts}
