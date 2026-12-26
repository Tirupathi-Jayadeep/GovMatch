"""Read-only SSC evidence reconciliation. The supplied snapshot cannot authorize publication."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from django.core.exceptions import ValidationError

from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.ssc_updates import apply_reviewed_updates
from recruitment.ingestion.ssc_routes import attach
from recruitment.ingestion.ssc_manifest import SUBJECTS

CYCLE = "Phase-XIV/2026"
PIN = "7775a99dcee97249555f051aa7621e0dab0e2113479db4477dddf0f7153affaf"
CODE = re.compile(r"\b[A-Z]{2}\d{5}\b", re.ASCII)
# Section 6, physical pages 5 and 6. Use the stated DOB intervals instead of
# deriving an inclusive completed-year maximum from the short age labels.
DOB = {
    (18, 25): ("2001-01-02", "2008-01-01", 5),
    (18, 27): ("1999-01-02", "2008-01-01", 5),
    (18, 28): ("1998-01-02", "2008-01-01", 5),
    (18, 30): ("1996-01-02", "2008-01-01", 5),
    (18, 35): ("1991-01-02", "2008-01-01", 6),
    (20, 25): ("2001-01-02", "2006-01-01", 6),
    (20, 30): ("1996-01-02", "2006-01-01", 6),
    (21, 27): ("1999-01-02", "2005-01-01", 6),
    (21, 28): ("1998-01-02", "2005-01-01", 6),
    (22, 28): ("1998-01-02", "2004-01-01", 6),
    (23, 28): ("1998-01-02", "2003-01-01", 6),
}


def load_index(path=None):
    if path:
        if Path(path).stat().st_size > 4_000_000:
            raise ValueError("SSC index is too large")
        index = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    else:
        from research.r16.priority.ssc_evidence import build

        index = build()
    if hashlib.sha256(json.dumps(index, sort_keys=True).encode()).hexdigest() != PIN:
        raise ValueError("SSC evidence differs from reviewed Phase XIV snapshot")
    apply_reviewed_updates(index)
    attach(index)
    return index


def _references(record, index):
    # Additions need the original advertisement for the cycle-wide provisions.
    refs = {"cycle_notice": index["SR10326"]["evidence"]["advertisement"]}
    refs.update({key: receipt for key, receipt in record["evidence"].items()
                 if key in {"advertisement", "withdrawal", "cancellation", "corrigendum"}})
    return {key: {k: v for k, v in receipt.items()
                  if k in {"path", "sha256", "utc", "checked_on"} or (k == "page" and key != "cycle_notice")}
            for key, receipt in refs.items()}


def report(record, index, post=None):
    """Return findings only. Never mix the exam level into the degree requirement."""
    refs = _references(record, index)
    low, high = record["age_min"], record["age_max"]
    start, end, page = DOB[low, high]
    detail = record["detail"]
    conflicts = list(record["conflicts"])
    fields = {"age_min": low, "age_max": high, "age_cutoff_date": "2026-01-01",
              "vacancies": record["advertised_seats"]}
    missing = []
    if post is not None:
        for key, expected in fields.items():
            value = post.notification.age_cutoff_date if key == "age_cutoff_date" else getattr(post, key)
            if value is None:
                missing.append(key)
            elif str(value) != str(expected):
                conflicts.append("different_" + key)
        if post.qualification_text or post.required_degree or post.pathways:
            conflicts.append("compare_existing_qualification_manually")
        else:
            missing.append("qualification")
    return {
        "code": record["code"], "cycle": record["cycle"], "title": record["title"],
        "department": record["department"], "status": record["status"],
        "review_required": True, "conflicts": conflicts,
        "missing_in_staged_record": missing if post is not None else None,
        "advertised": fields,
        "base_dob_inclusive": {"earliest": start, "latest": end, "cycle_notice_page": page},
        "original_qualification_cutoff": "2026-05-04", "cutoffs_cycle_notice_page": 12,
        "qualification": None if not detail else {
            "state": "conditional", "routes": detail["paths"],
            "common_note_offset": detail["common_note_offset"],
            "subject_sha256": detail["subject_text_sha256"], "observed_at": detail["utc"],
            "url": record["evidence"]["public_page"],
        },
        "evidence": refs,
        "revision": record.get("revision"),
        "blockers": ["historical_snapshot", "verify_later_amendments", "verify_concessions",
                     "explicit_dob_window_required"]
        + ([] if detail else ["missing_qualification"])
        + ([] if record["status"] == "unverified" else [record["status"]]),
    }


def reconcile(post, index):
    """Bind a pending SSC post to its exact advertisement and one explicit identifier."""
    notice = post.notification
    source = notice.source
    if not source or (source.code or source.name) not in {"SSC", "Staff Selection Commission"}:
        raise ValueError("Not an SSC source")
    if notice.review_state != "pending" or not notice.is_current:
        raise ValueError("Only current pending notices may be reconciled")
    codes = CODE.findall(post.post_name.upper())
    if len(codes) != 1 or codes[0] not in index:
        raise ValueError("Expected a single known SSC code in the post name")
    code = codes[0]
    record = index[code]
    ad = record["evidence"]["advertisement"]
    if (record["cycle"] != CYCLE or ad["path"] != notice.url or ad["sha256"] != notice.content_hash):
        raise ValueError("Post code and advertisement version do not identify the same cycle")
    # Strip only the identifier wrapper. Parentheses can be part of the job title.
    name = re.sub(rf"\[{code}\]|\({code}\)|{code}", "", post.post_name.upper())
    name = " ".join(name.strip(" :–-").split())
    if name != " ".join(record["title"].upper().split()):
        raise ValueError("Post title and official code do not agree")
    return report(record, index, post)


def summary(index):
    return {
        "cycle": CYCLE, "review_required": True, "total": len(index),
        "statuses": dict(Counter(row["status"] for row in index.values())),
        "additional_revision_scope": dict(Counter(
            row["revision"]["kind"] for row in index.values() if "revision" in row
        )),
        "base_dob_windows": sum((r["age_min"], r["age_max"]) in DOB for r in index.values()),
        "conditional_qualifications": sum(bool(r["detail"]) for r in index.values()),
        "missing_qualifications": sum(not r["detail"] for r in index.values()),
        "missing_qualifications_scope": "Codes without a conditional route summary",
        "receipts_without_summary": sum(code in SUBJECTS and not row["detail"]
                                        for code, row in index.items()),
        "subject_receipts": len(SUBJECTS),
        "without_subject_receipt": len(index.keys() - SUBJECTS.keys()),
        "conflicting_codes": sorted(k for k, v in index.items() if v["conflicts"]),
    }


def verify_documents(records, index):
    """Re-read only official PDFs from the pinned index, never URLs from staged records."""
    documents = {r["path"]: r["sha256"] for record in records
                 for r in _references(record, index).values()}
    results = {}
    with SafeHTTPClient() as client:
        for url, expected in sorted(documents.items()):
            try:
                actual = hashlib.sha256(download_pdf(client, url)).hexdigest()
                results[url] = "matched" if actual == expected else "changed"
            except IngestionError as exc:
                results[url] = exc.code
            except ValidationError:
                results[url] = "invalid_pdf"
    return results
