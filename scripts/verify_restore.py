"""Create a private live snapshot and restore ONLY to a new isolated retained database."""

from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402
import psycopg2  # noqa: E402
from psycopg2 import sql  # noqa: E402
from recruitment.legacy_migration import file_sha, protect, read_target, sha  # noqa: E402


def main():
    expected = json.loads((ROOT / "docs/django-phase10-postimport-reconciliation.json").read_text())["target"]
    if read_target("govmatch_db") != expected:
        raise RuntimeError("Live target changed; stop before backup/restore")
    name = "govmatch_restore_" + uuid.uuid4().hex
    directory = ROOT / (".phase11-restore-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8] + ".tmp")
    protect(directory, create=True)
    params = connection.get_connection_params()
    env = os.environ.copy()
    for key, pg in (("password", "PGPASSWORD"), ("user", "PGUSER"), ("host", "PGHOST"), ("port", "PGPORT")):
        if params.get(key):
            env[pg] = str(params[key])
    binary = Path(os.environ.get("GOVMATCH_PG_BIN", r"C:\Users\admin\PostgreSQL\17\pgsql\bin" if os.name == "nt" else "/usr/bin"))
    suffix = ".exe" if os.name == "nt" else ""
    dump = directory / "postmigration-postgresql.dump"
    subprocess.run([str(binary / ("pg_dump" + suffix)), "--format=custom", "--no-owner", "--no-acl", "--no-password", "--dbname=" + params["dbname"], "--file=" + str(dump)], env=env, capture_output=True, check=True)
    digest = file_sha(dump)
    subprocess.run([str(binary / ("pg_restore" + suffix)), "--list", str(dump)], capture_output=True, check=True)
    pdfs, copies = {}, directory / "restored-pdfs"
    copies.mkdir()
    storage = Path(settings.RECRUITMENT_PDF_ROOT)
    for original in sorted(storage.rglob("*.pdf")):
        relative = original.relative_to(storage)
        if original.is_symlink() or not original.resolve().is_relative_to(storage.resolve()):
            raise RuntimeError("Unsafe private PDF source")
        destination = copies / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with original.open("rb") as source, destination.open("xb") as target:
            shutil.copyfileobj(source, target)
        if file_sha(original) != file_sha(destination):
            raise RuntimeError("Private PDF backup mismatch")
        pdfs[relative.as_posix()] = file_sha(original)
    if len(pdfs) != 31 or read_target("govmatch_db") != expected:
        raise RuntimeError("Live snapshot changed; stop")
    protect(directory)
    # The destination is randomly named and explicitly absent; never restore an existing DB.
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_database WHERE datname=%s", [name])
        if cursor.fetchone():
            raise RuntimeError("Restore destination already exists")
        (directory / "attempt.json").write_text(json.dumps({"isolated_database": name, "postgresql_dump_sha256": digest, "state": "destination_verified_absent"}), encoding="utf-8")
        cursor.execute("CREATE DATABASE " + connection.ops.quote_name(name))
        cursor.execute("REVOKE CONNECT ON DATABASE " + connection.ops.quote_name(name) + " FROM PUBLIC")
    subprocess.run([str(binary / ("pg_restore" + suffix)), "--no-owner", "--no-acl", "--exit-on-error", "--single-transaction", "--no-password", "--dbname=" + name, str(dump)], env=env, capture_output=True, check=True)
    clone_params = dict(params, dbname=name)
    with closing(psycopg2.connect(**clone_params)) as raw:
        raw.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with raw.cursor() as cursor:
            cursor.execute("SET LOCAL TIME ZONE 'UTC'")
            counts, digests = {}, {}
            for table in expected["counts"]:
                cursor.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table)))
                rows = sorted(sha(list(row)) for row in cursor.fetchall())
                counts[table], digests[table] = len(rows), sha(rows)
            if counts != expected["counts"] or sha(digests) != expected["sha256"]:
                raise RuntimeError("Restored counts or complete payload fingerprint mismatch")
            cursor.execute("SELECT count(*) FROM pg_constraint WHERE contype IN ('f','u','p','c') AND NOT convalidated")
            if cursor.fetchone()[0]:
                raise RuntimeError("Unvalidated restored constraint")
            orphan_checks = 0
            for model in apps.get_models(include_auto_created=True):
                if model._meta.db_table not in counts:
                    continue
                for field in model._meta.local_fields:
                    if field.is_relation and field.many_to_one:
                        target = field.remote_field.model
                        cursor.execute(sql.SQL("SELECT count(*) FROM {} c LEFT JOIN {} p ON c.{}=p.{} WHERE c.{} IS NOT NULL AND p.{} IS NULL").format(
                            sql.Identifier(model._meta.db_table), sql.Identifier(target._meta.db_table),
                            sql.Identifier(field.column), sql.Identifier(field.target_field.column),
                            sql.Identifier(field.column), sql.Identifier(field.target_field.column),
                        ))
                        if cursor.fetchone()[0]:
                            raise RuntimeError("Restored orphan foreign key")
                        orphan_checks += 1
    child = dict(os.environ, DB_NAME=name, RECRUITMENT_PDF_ROOT=str(copies), ENVIRONMENT="testing")
    code = "import django; django.setup(); from django.core.management import call_command; call_command('check'); call_command('migrate',check=True); from scripts.audit_postmigration import audit; r=audit(); assert r['imported']==289 and r['archived']==246; from config.urls import health_check; from django.test import RequestFactory; assert health_check(RequestFactory().get('/health/')).status_code==200; print('Restored Django connectivity, full source reconciliation and health verified')"
    completed = subprocess.run([sys.executable, "-c", code], env=child, capture_output=True, text=True)
    if completed.returncode:
        raise RuntimeError("Isolated application verification failed; inspect retained environment")
    if file_sha(dump) != digest or read_target("govmatch_db") != expected:
        raise RuntimeError("Post-restore live or backup integrity changed")
    report = {
        "restored": True, "isolated_database": name, "retained_not_deleted": True,
        "public_database_connect_revoked": True,
        "backup_directory": str(directory), "postgresql_dump_sha256": digest,
        "private_pdf_manifest": pdfs, "restored_counts": counts, "restored_sha256": sha(digests),
        "all_counts_and_payloads_match_live": True, "foreign_key_orphan_checks": orphan_checks,
        "orphan_records": 0, "all_constraints_validated": True,
        "django_connectivity_health_and_complete_reconciliation": True,
        "live_database_unchanged": True, "real_login_email_or_scheduling": False,
        "scope": "Actual populated local PostgreSQL backup restored; production-host storage/roles/DR remain manual",
    }
    (directory / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    protect(directory)
    (ROOT / "docs/django-phase11-restore.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "private_pdf_manifest"}, indent=2))


if __name__ == "__main__":
    main()
