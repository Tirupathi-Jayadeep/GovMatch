"""Approved archival and read-only planning; audited execution is in legacy_import."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone

import psycopg2
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection

from recruitment.validators import validate_official_url, validate_pdf_content

FORMAT = "govmatch-private-legacy-v1"
PRIVATE_DIRECTORY = "private-migration-data"
FIELDS = {
    "users": "id email full_name picture_url google_sub created_at last_login hashed_password role is_verified two_factor_enabled otp_code otp_expires_at otp_attempts reset_token reset_token_expires_at notification_pref_new_jobs notification_pref_deadlines notification_pref_profile_updates notification_pref_email otp_purpose otp_last_sent_at",
    "user_sessions": "id user_id session_token device browser last_active is_active expires_at",
    "profiles": "id dob gender category pwd ex_serviceman state education_level degree branch specialization percentage cgpa experience preferred_sectors profile_name full_name is_active user_id",
    "sources": "id name base_url notifications_url last_checked robots_ok",
    "notifications": "id source_id title url apply_url pdf_path raw_text published_on last_date age_cutoff_date status ingested_by last_verified",
    "posts": "id notification_id post_name vacancies salary age_min age_max qualification_text required_degree required_branch min_percentage experience gender_restriction state_restriction description confidence needs_review source_clause source_page criteria_hash",
    "eligibility_results": "id profile_id post_id verdict reasons quoted_clause checked_on result_status applied_on application_ref application_notes last_verified criteria_hash",
    "alerts": "id type notification_id post_id message created_at dismissed user_id",
    "alembic_version": "version_num",
}
RELATIONS = {
    "user_sessions": {"user_id": "users"},
    "profiles": {"user_id": "users"},
    "notifications": {"source_id": "sources"},
    "posts": {"notification_id": "notifications"},
    "eligibility_results": {"profile_id": "profiles", "post_id": "posts"},
    "alerts": {"user_id": "users", "notification_id": "notifications", "post_id": "posts"},
}
REQUIRED_PARENTS = {
    ("user_sessions", "user_id"),
    ("posts", "notification_id"),
    ("eligibility_results", "profile_id"),
    ("eligibility_results", "post_id"),
}
SECRETS = {
    "users": {"hashed_password", "otp_code", "reset_token"},
    "user_sessions": {"session_token"},
}
TARGETS = {
    "users": "accounts_user",
    "user_sessions": "accounts_user_session",
    "profiles": "accounts_profile",
    "sources": "recruitment_source",
    "notifications": "recruitment_notification",
    "posts": "recruitment_post",
    "eligibility_results": "eligibility_result",
    "alerts": "notifications_alert",
}


class MigrationIssue(Exception):
    """Messages contain codes and source identities, never payload values."""


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
        default=str,
    ).encode("utf-8")


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def key(table, source_id):
    return f"{table}:{source_id}"


def read_source(source, expected_sha, *, batch_size=200):
    source = Path(source).resolve(strict=True)
    if len(expected_sha) != 64 or file_sha(source) != expected_sha:
        raise MigrationIssue("source_checksum_mismatch")
    if any(Path(str(source) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise MigrationIssue("source_sidecar_present")
    rows, schema = {}, {}
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        if tuple(db.execute("PRAGMA integrity_check").fetchone()) != ("ok",):
            raise MigrationIssue("source_integrity_failure")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables != set(FIELDS):
            raise MigrationIssue("unsupported_source_tables")
        for table, fields in FIELDS.items():
            columns = [dict(r) for r in db.execute(f'PRAGMA table_info("{table}")')]
            if {r["name"] for r in columns} != set(fields.split()):
                raise MigrationIssue(f"unsupported_source_columns:{table}")
            schema[table] = columns
            pk = "version_num" if table == "alembic_version" else "id"
            cursor = db.execute(f'SELECT * FROM "{table}" ORDER BY "{pk}"')
            rows[table] = {}
            while batch := cursor.fetchmany(batch_size):
                for record in batch:
                    row = dict(record)
                    if not row[pk] or (
                        pk == "id" and (not isinstance(row[pk], int) or row[pk] < 1)
                    ):
                        raise MigrationIssue(f"invalid_source_identifier:{table}")
                    rows[table][row[pk]] = row
                if sum(map(len, rows.values())) > 100_000:
                    raise MigrationIssue("source_exceeds_reviewed_graph_limit")
    if file_sha(source) != expected_sha:
        raise MigrationIssue("source_changed_during_read")
    return rows, schema


def relationships(table, row):
    return [
        {"field": field, "table": parent, "source_id": row[field]}
        for field, parent in RELATIONS.get(table, {}).items()
        if row[field] is not None
    ]


def classify(rows):
    reasons = {key(t, pk): set() for t, records in rows.items() for pk in records}
    for table, records in rows.items():
        for pk, row in records.items():
            for field, parent in RELATIONS.get(table, {}).items():
                value = row[field]
                if (value is None and (table, field) in REQUIRED_PARENTS) or (
                    value is not None and value not in rows[parent]
                ):
                    raise MigrationIssue(f"missing_parent:{table}:{pk}:{field}")
    for table in ("users", "sources"):
        field = "email" if table == "users" else "name"
        values = [row[field].strip().casefold() for row in rows[table].values()]
        if len(set(values)) != len(values):
            raise MigrationIssue(f"ambiguous_source_identity:{table}")
    pairs = [(r["profile_id"], r["post_id"]) for r in rows["eligibility_results"].values()]
    if len(set(pairs)) != len(pairs):
        raise MigrationIssue("duplicate_source_evaluation_pair")
    for pk, row in rows["sources"].items():
        try:
            validate_official_url(row["base_url"])
            validate_official_url(row["notifications_url"])
        except ValidationError:
            raise MigrationIssue(f"unapproved_source_url_conflict:sources:{pk}") from None
    for pk, row in rows["profiles"].items():
        if row["user_id"] is None:
            reasons[key("profiles", pk)].add("unowned_profile")
    for pk in rows["user_sessions"]:
        reasons[key("user_sessions", pk)].add("legacy_session_disabled")
    for pk, row in rows["alerts"].items():
        if row["user_id"] is None:
            reasons[key("alerts", pk)].add("unowned_alert")
    for pk, row in rows["notifications"].items():
        for field in ("url", "apply_url"):
            if field == "apply_url" and not row[field]:
                continue
            try:
                validate_official_url(row[field])
            except ValidationError:
                reasons[key("notifications", pk)].add("invalid_official_" + field)
    for pk, row in rows["posts"].items():
        if (
            row["age_min"] is not None
            and row["age_max"] is not None
            and row["age_min"] > row["age_max"]
        ):
            reasons[key("posts", pk)].add("reversed_age_range")
        if any(row[f] is not None and row[f] < 0 for f in ("age_min", "age_max", "vacancies")):
            raise MigrationIssue(f"unapproved_numeric_conflict:posts:{pk}")
    for pk, row in rows["alerts"].items():
        if (
            row["post_id"]
            and row["notification_id"]
            and rows["posts"][row["post_id"]]["notification_id"] != row["notification_id"]
        ):
            raise MigrationIssue(f"inconsistent_alert_parent:alerts:{pk}")
    changed = True
    while changed:
        changed = False
        for table, records in rows.items():
            for pk, row in records.items():
                own = reasons[key(table, pk)]
                for ref in relationships(table, row):
                    parent = key(ref["table"], ref["source_id"])
                    reason = "dependent_on:" + parent
                    if reasons[parent] and reason not in own:
                        own.add(reason)
                        changed = True
    return reasons


def sanitized(table, row):
    fields = {k: v for k, v in row.items() if k not in SECRETS.get(table, set())}
    transformations = {}
    if table == "user_sessions":
        transformations = {"is_active": {"source": row["is_active"], "archive": False}}
        fields["is_active"] = False
    return fields, sorted(SECRETS.get(table, set()) & row.keys()), transformations


def source_context(rows, reasons):
    result = []
    for table in FIELDS:
        for pk, row in rows[table].items():
            fields, redactions, transformations = sanitized(table, row)
            refs = relationships(table, row)
            for ref in refs:
                ref["disposition"] = (
                    "archived"
                    if reasons[key(ref["table"], ref["source_id"])]
                    else "proposed_active"
                )
            result.append(
                {
                    "table": table,
                    "source_id": pk,
                    "fields": fields,
                    "redacted_fields": redactions,
                    "transformations": transformations,
                    "relationships": refs,
                    "reasons": sorted(reasons[key(table, pk)]),
                    "disposition": "evidence"
                    if table == "alembic_version"
                    else ("archived" if reasons[key(table, pk)] else "proposed_active"),
                }
            )
    return result


def pdf_inventory(source, rows):
    root = Path(source).resolve().parent
    pdf_root = (root / "data/pdfs").resolve()
    refs, result = {}, []
    for pk, row in rows["notifications"].items():
        if not row["pdf_path"]:
            continue
        path = (root / row["pdf_path"]).resolve()
        if not path.is_relative_to(pdf_root) or not path.is_file():
            raise MigrationIssue(f"unsafe_or_missing_pdf:notifications:{pk}")
        refs.setdefault(path, []).append(pk)
    files = sorted(pdf_root.rglob("*.pdf")) if pdf_root.exists() else []
    if set(map(Path.resolve, files)) != set(refs):
        raise MigrationIssue("pdf_membership_mismatch")
    for path in files:
        if path.is_symlink():
            raise MigrationIssue("pdf_symlink")
        validate_pdf_content(path.read_bytes())
        result.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": file_sha(path),
                "notification_ids": refs[path.resolve()],
                "bytes": path.stat().st_size,
            }
        )
    return result


def plan_source(source, expected_sha):
    rows, schema = read_source(source, expected_sha)
    reasons = classify(rows)
    context = source_context(rows, reasons)
    # Exact duplicate payloads with different IDs also require review, rather than PK-only insertion.
    for table in TARGETS:
        identities = set()
        for record in context:
            if record["table"] != table or record["disposition"] != "proposed_active":
                continue
            identity = sha({k: v for k, v in record["fields"].items() if k != "id"})
            if identity in identities:
                raise MigrationIssue(f"duplicate_source_logical_record:{table}")
            identities.add(identity)
    counts = {}
    for table in FIELDS:
        archived = sum(bool(reasons[key(table, pk)]) for pk in rows[table])
        counts[table] = {
            "source": len(rows[table]),
            "archived": archived,
            "proposed_insert": 0 if table == "alembic_version" else len(rows[table]) - archived,
            "evidence_only": len(rows[table]) if table == "alembic_version" else 0,
            "actual_inserted": 0,
            "matched_reused": 0,
            "excluded_records": 0,
        }
    return {
        "source_sha256": expected_sha,
        "source_root": str(Path(source).resolve().parent),
        "rows": rows,
        "schema": schema,
        "context": context,
        "counts": counts,
        "pdfs": pdf_inventory(source, rows),
    }


def read_target(target_database):
    if connection.vendor != "postgresql" or connection.settings_dict["NAME"] != target_database:
        raise MigrationIssue("explicit_postgresql_target_mismatch")
    # Independent read-only transaction also works when callers hold Django test transactions.
    with closing(psycopg2.connect(**connection.get_connection_params())) as raw:
        raw.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with raw.cursor() as cursor:
            cursor.execute("SET LOCAL TIME ZONE 'UTC'")
            cursor.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
            )
            names = [r[0] for r in cursor.fetchall()]
            counts, digests = {}, {}
            for name in names:
                cursor.execute("SELECT * FROM " + connection.ops.quote_name(name))
                values = []
                while batch := cursor.fetchmany(200):
                    values.extend(sha(list(row)) for row in batch)
                    if len(values) > 100_000:
                        raise MigrationIssue("target_exceeds_reviewed_graph_limit")
                values.sort()
                counts[name], digests[name] = len(values), sha(values)
    return {
        "database": target_database,
        "host": str(connection.settings_dict["HOST"]),
        "port": str(connection.settings_dict["PORT"]),
        "counts": counts,
        "sha256": sha(digests),
    }


def dry_run(plan, target, archive_verified=False):
    conflicts = []
    for table in TARGETS.values():
        if target["counts"].get(table, 0):
            conflicts.append({"code": "nonempty_target_requires_merge_review", "table": table})
    return {
        "mode": "dry-run",
        "source_sha256": plan["source_sha256"],
        "target": target,
        "counts": plan["counts"],
        "archive_verified": archive_verified,
        "context_records": len(plan["context"]),
        "pdf_files_verified": len(plan["pdfs"]),
        "critical_conflicts": conflicts,
        "ready_for_import": False,
        "import_implemented": False,
        "approval_required": True,
        "warnings": [
            "normal_rows_are_proposed_not_inserted",
            "legacy_password_compatibility_not_enabled",
            "legacy_admin_permissions_not_granted",
            "publication_policy_requires_import_review",
            "nonempty_target_merge_not_implemented",
            "no_live_authentication_test",
        ],
    }


def check_private_root(root):
    root = Path(root).absolute()
    if root.name != PRIVATE_DIRECTORY:
        raise MigrationIssue("archive_requires_dedicated_private_directory_name")
    for path in (root, *root.parents):
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise MigrationIssue("archive_path_has_link")
    resolved = root.resolve()
    prohibited = [
        Path(settings.STATIC_ROOT).resolve(),
        *(Path(p).resolve() for p in settings.STATICFILES_DIRS),
        Path(settings.BASE_DIR, "templates").resolve(),
        Path(settings.BASE_DIR, "data/pdfs").resolve(),
        Path(settings.RECRUITMENT_PDF_ROOT).resolve(),
    ]
    if any(resolved.is_relative_to(path) or path.is_relative_to(resolved) for path in prohibited):
        raise MigrationIssue("archive_overlaps_served_storage")
    return resolved


def protect(path, *, create=False):
    path = Path(path)
    if create:
        # Python 3.13's Windows mode=0700 adds an explicit Administrators ACE.
        # Start empty with inherited ACL, replace it before writing any payload.
        path.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        if os.name == "nt":
            who = subprocess.run(
                ["whoami"], capture_output=True, text=True, check=True
            ).stdout.strip()
            result = subprocess.run(
                [
                    "icacls",
                    str(path),
                    "/inheritance:r",
                    "/grant:r",
                    who + ":(OI)(CI)F",
                    "SYSTEM:(OI)(CI)F",
                ],
                capture_output=True,
            )
            if result.returncode:
                raise MigrationIssue("archive_acl_setup_failed")
    if os.name == "nt":
        # Verify effective ACL identities rather than assuming chmod protects Windows files.
        script = "$ErrorActionPreference='Stop'; $p=$env:GOVMATCH_ARCHIVE_ACL_PATH; $a=Get-Acl -LiteralPath $p; $u=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; if(-not $a.AreAccessRulesProtected){exit 1}; $all=@((Get-Item -LiteralPath $p))+@(Get-ChildItem -LiteralPath $p -Recurse -Force); foreach($item in $all){foreach($r in (Get-Acl -LiteralPath $item.FullName).Access){if($r.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value -notin @($u,'S-1-5-18')){exit 2}}}"
        env = os.environ.copy()
        env["GOVMATCH_ARCHIVE_ACL_PATH"] = str(path)
        if subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env=env,
            capture_output=True,
        ).returncode:
            raise MigrationIssue("archive_acl_verification_failed")
    elif stat.S_IMODE(path.stat().st_mode) & 0o077 or path.stat().st_uid != os.getuid():
        raise MigrationIssue("archive_permissions_not_private")


def expected_files(plan, created_at):
    archived = [
        dict(record, archived_at=created_at)
        for record in plan["context"]
        if record["disposition"] == "archived"
    ]
    return {
        "context.jsonl": b"".join(canonical(row) + b"\n" for row in plan["context"]),
        "archived.jsonl": b"".join(canonical(row) + b"\n" for row in archived),
        "schema.json": canonical(plan["schema"]),
        "pdfs.json": canonical(plan["pdfs"]),
    }


def verify_archive(root, plan):
    root = check_private_root(root)
    protect(root)
    bundle = root / plan["source_sha256"]
    if (
        bundle.is_symlink()
        or (hasattr(bundle, "is_junction") and bundle.is_junction())
        or not bundle.is_dir()
    ):
        raise MigrationIssue("archive_bundle_missing_or_linked")
    for path in bundle.rglob("*"):
        if (
            path.is_symlink()
            or (hasattr(path, "is_junction") and path.is_junction())
            or not path.is_file()
        ):
            raise MigrationIssue("archive_member_not_regular")
        if os.name != "nt" and (
            stat.S_IMODE(path.stat().st_mode) & 0o077 or path.stat().st_uid != os.getuid()
        ):
            raise MigrationIssue("archive_member_permissions_not_private")
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    if manifest.get("format") != FORMAT or manifest.get("source_sha256") != plan["source_sha256"]:
        raise MigrationIssue("archive_identity_mismatch")
    created_at = manifest["created_at"]
    if datetime.fromisoformat(created_at).tzinfo is None:
        raise MigrationIssue("archive_timestamp_not_aware")
    expected = expected_files(plan, created_at)
    if set(p.name for p in bundle.iterdir()) != set(expected) | {
        "manifest.json",
        "manifest.sha256",
    }:
        raise MigrationIssue("archive_membership_mismatch")
    if (bundle / "manifest.sha256").read_text().strip() != file_sha(bundle / "manifest.json"):
        raise MigrationIssue("archive_manifest_checksum_mismatch")
    for name, content in expected.items():
        if (bundle / name).read_bytes() != content or manifest["files"].get(name) != hashlib.sha256(
            content
        ).hexdigest():
            raise MigrationIssue("archive_content_mismatch:" + name)
    if manifest["counts"] != plan["counts"]:
        raise MigrationIssue("archive_reconciliation_mismatch")
    return {
        "verified": True,
        "bundle": str(bundle),
        "manifest_sha256": file_sha(bundle / "manifest.json"),
        "archived_records": sum(v["archived"] for v in plan["counts"].values()),
        "context_records": len(plan["context"]),
        "created_at": created_at,
    }


def commit_bundle(staging, bundle):
    """Preserve atomic no-overwrite commit despite transient Windows scanner handles."""
    for attempt in range(6):
        if bundle.exists():
            raise MigrationIssue("archive_destination_already_exists")
        try:
            os.rename(staging, bundle)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in {5, 32, 33} or attempt == 5:
                raise
            time.sleep(0.05 * (2**attempt))


def archive_only(root, plan):
    root = check_private_root(root)
    if root.exists():
        protect(root)
    else:
        protect(root, create=True)
    lock = root / ".archive.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise MigrationIssue("archive_locked_operator_review_required") from None
    try:
        with os.fdopen(descriptor, "wb") as lock_stream:
            lock_stream.write(
                canonical(
                    {
                        "pid": os.getpid(),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "source_sha256": plan["source_sha256"],
                    }
                )
            )
            lock_stream.flush()
            os.fsync(lock_stream.fileno())
        bundle = root / plan["source_sha256"]
        if bundle.exists():
            return verify_archive(root, plan)
        staging = root / (".staging-" + uuid.uuid4().hex)
        staging.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        created = datetime.now(timezone.utc).isoformat()
        files = expected_files(plan, created)
        manifest = {
            "format": FORMAT,
            "created_at": created,
            "source_sha256": plan["source_sha256"],
            "counts": plan["counts"],
            "files": {name: hashlib.sha256(value).hexdigest() for name, value in files.items()},
            "credential_policy": "password hashes, OTP/reset/session tokens omitted; original proof only in protected source/backups",
            "context_policy": "sanitized full relationship context is not a second migration disposition",
        }
        files["manifest.json"] = canonical(manifest)
        files["manifest.sha256"] = (
            hashlib.sha256(files["manifest.json"]).hexdigest().encode() + b"\n"
        )
        for name, value in files.items():
            fd = os.open(staging / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(value)
                stream.flush()
                os.fsync(stream.fileno())
        # Only a fresh staging directory is renamed; existing bundles are never replaced.
        commit_bundle(staging, bundle)
        return verify_archive(root, plan)
    finally:
        lock.unlink()
