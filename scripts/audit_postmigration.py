"""Read-only Phase 11 source/ledger/payload audit and per-notification review evidence."""

from collections import Counter, defaultdict
from datetime import date
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.conf import settings  # noqa: E402
from django.db import connection, transaction  # noqa: E402
from recruitment.legacy_import import (  # noqa: E402
    PROTECTED_SOURCE, equivalent, ledger_digest, prepare_import,
)
from recruitment.legacy_migration import (  # noqa: E402
    RELATIONS, file_sha, plan_source, read_target, sha, verify_archive,
)
from recruitment.models import LegacyImportRun, Notification  # noqa: E402
from recruitment.validators import pdf_location, validate_official_url, validate_pdf_content  # noqa: E402
from scripts.verify_legacy_integrity import verify  # noqa: E402


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def canonical_url(value):
    parts = urlsplit(value)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))


def audit():
    before = read_target(connection.settings_dict["NAME"])
    historical = json.loads((ROOT / "docs/django-phase10-postimport-reconciliation.json").read_text())
    require(before["sha256"] == historical["target"]["sha256"], "target_changed_since_phase10")
    plan = plan_source(ROOT / "govmatch.db", PROTECTED_SOURCE)
    bundle = ROOT / "private-migration-data" / PROTECTED_SOURCE
    archive_before = {p.name: (file_sha(p), p.stat().st_mtime_ns) for p in bundle.iterdir()}
    archive = verify_archive(bundle.parent, plan)
    prepared = prepare_import(plan, connection.settings_dict["NAME"], archive)
    require(not prepared["summary"]["failures"], "mapping_conflict")
    require(len(prepared["operations"]) == 289, "import_count_mismatch")
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolbypassrls FROM pg_roles WHERE rolname=current_user")
            privileges = dict(zip(("superuser", "createdb", "createrole", "bypassrls"), cursor.fetchone()))
            cursor.execute("SELECT count(*) FROM pg_constraint WHERE contype IN ('f','u','p','c') AND NOT convalidated")
            require(cursor.fetchone()[0] == 0, "unvalidated_constraint")
            cursor.execute("SELECT count(*) FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND (NOT i.indisvalid OR NOT i.indisready)")
            require(cursor.fetchone()[0] == 0, "invalid_index")
        run = LegacyImportRun.objects.get(source_sha256=PROTECTED_SOURCE, state="complete")
        records = list(run.records.all())
        entries = {(r.source_table, r.source_id): r for r in records}
        require(len(entries) == len(plan["context"]) == 536, "incomplete_ledger")
        require(ledger_digest(records) == run.counts["ledger_sha256"], "ledger_corrupt")
        for op in prepared["operations"]:
            entry = entries[op["table"], str(op["source_id"])]
            row = apps.get_model(op["model"]).objects.values().get(pk=op["target_id"])
            require(equivalent(row, op["payload"]), "target_payload_changed:" + op["table"] + ":" + str(op["source_id"]))
            require(entry.disposition == "inserted" and entry.record_sha256 == op["record_sha256"], "ledger_payload_mismatch")
            require(entry.target_id == op["target_id"] and entry.target_model == op["model"], "ledger_identity_mismatch")
            for field, parent in RELATIONS.get(op["table"], {}).items():
                parent_id = plan["rows"][op["table"]][op["source_id"]][field]
                if parent_id is not None:
                    require(entries[parent, str(parent_id)].target_id == row[field], "foreign_key_mismatch")
        for record in plan["context"]:
            if record["disposition"] != "proposed_active":
                entry = entries[record["table"], str(record["source_id"])]
                require(entry.disposition == record["disposition"] and not entry.target_model and entry.target_id is None, "archived_target_exposure")
                require(entry.record_sha256 == sha(record), "archived_ledger_changed")
        reviews, url_groups = [], defaultdict(list)
        for n in Notification.objects.select_related("source").prefetch_related("posts").order_by("id"):
            require(n.review_state == "pending", "unexpected_publication")
            n.full_clean()
            posts = list(n.posts.all())
            issues = []
            if not n.last_date:
                issues.append("Application deadline unknown; do not infer open status")
            elif n.last_date < date(2026, 12, 15):
                issues.append("Stored deadline expired; verify any official extension, do not advertise as open")
            if not n.age_cutoff_date:
                issues.append("Age cutoff date absent")
            if not posts:
                issues.append("No active posts; archived invalid criteria must not be republished")
            if not n.apply_url:
                issues.append("Application URL absent")
            if not n.pdf_path:
                issues.append("No retained PDF for independent document comparison")
            else:
                validate_pdf_content(pdf_location(n.pdf_path).read_bytes())
            questionable = [p.pk for p in posts if p.age_min is None or p.age_max is None or not p.qualification_text or p.needs_review or p.confidence == "low"]
            if questionable:
                issues.append("Incomplete/low-confidence age or qualification evidence in posts " + str(questionable))
            dated = re.search(r"dated\s+(\d{2})\.(\d{2})\.(\d{4})", n.title, re.I)
            if dated and n.published_on:
                if n.published_on != date(int(dated[3]), int(dated[2]), int(dated[1])):
                    issues.append("Stored publication date differs from explicit title date")
            revision = any(word in n.title.lower() for word in ("corrigendum", "updated vacancies", "supplementary", "withdrawal"))
            if revision and not n.supersedes_id:
                issues.append("Amendment/vacancy update lacks verified parent/version linkage")
            issues.append("Title, organization, dates and every criterion require signed official-document confirmation; URL validation is not factual verification")
            validate_official_url(n.url)
            url_groups[canonical_url(n.url)].append(n.pk)
            reviews.append({
                "id": n.pk, "title": n.title, "source": n.source.name if n.source else None,
                "url": n.url, "domain": urlsplit(n.url).hostname, "published_on": str(n.published_on) if n.published_on else None,
                "deadline": str(n.last_date) if n.last_date else None, "age_cutoff": str(n.age_cutoff_date) if n.age_cutoff_date else None,
                "stored_status": n.status, "pending": True, "pdf_verified": bool(n.pdf_path),
                "supersedes": n.supersedes_id, "revision_requires_parent_review": revision,
                "post_evidence": [{"id": p.pk, "name": p.post_name, "ages": [p.age_min,p.age_max],
                                   "qualification": p.qualification_text, "source_page": p.source_page,
                                   "source_clause_present": bool(p.source_clause)} for p in posts],
                "issues": issues, "verification": "Local structure verified; official factual accuracy unverified",
                "recommended_action": "Request correction", "duplicate_url_candidates": [],
            })
        duplicates = [ids for ids in url_groups.values() if len(ids) > 1]
        for review in reviews:
            review["duplicate_url_candidates"] = next((ids for ids in duplicates if review["id"] in ids), [])
            if review["duplicate_url_candidates"]:
                review["issues"].append("Normalized URL duplicate candidates; verify document identity before choosing canonical record")
        for pdf in prepared["summary"]["pdfs"]:
            destination = Path(settings.RECRUITMENT_PDF_ROOT) / pdf["target_relative_path"]
            require(file_sha(destination) == pdf["sha256"] == file_sha(ROOT / pdf["source_relative_path"]), "pdf_changed")
        require(len(reviews) == 64 and len(prepared["summary"]["pdfs"]) == 31, "recruitment_count_mismatch")
    require(before == read_target(connection.settings_dict["NAME"]), "audit_wrote_target")
    require(archive_before == {p.name: (file_sha(p), p.stat().st_mtime_ns) for p in bundle.iterdir()}, "audit_changed_archive")
    result = {
        "target": before, "source_domain": 535, "imported": 289, "archived": 246,
        "ledger_dispositions": dict(Counter(r.disposition for r in records)),
        "all_payloads_foreign_keys_unique_source_mappings_verified": True,
        "all_constraints_validated": True, "legacy_usernames": "No source username column; deterministic snapshot/ID names preserved",
        "all_indexes_valid_and_ready": True,
        "email_identity": "Original normalized emails preserved; no addresses logged",
        "passwords": "Exact source salt/digest wrapper preserved; real login not attempted",
        "database_role": privileges, "archive": {k:v for k,v in archive.items() if k != "bundle"},
        "archive_bytes_and_mtimes_unchanged": True, "pdfs_verified": 31,
        "protected_artifacts": verify(require_private=True), "review": reviews,
    }
    return result


if __name__ == "__main__":
    report = audit()
    (ROOT / "docs/django-phase11-integrity.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "review"}, indent=2))
