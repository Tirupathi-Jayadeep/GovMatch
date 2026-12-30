"""Development routing diagnostics on exact official PDFs. No independent score or DB writes."""
# ruff: noqa: E402
import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from recruitment.ingestion.hybrid import analyze
from recruitment.ingestion.http import IngestionError, SafeHTTPClient, canonical_url
from recruitment.ingestion.pdf import download_pdf
from recruitment.validators import MAX_PDF_BYTES
from urllib.parse import urlsplit

MANIFEST = ROOT / "research/notification_benchmark/development.csv"
STORE = ROOT / "private_pdfs/benchmark100"
HOSTS = {"www.ibps.in", "egazette.gov.in", "psc.ap.gov.in", "ssc.gov.in", "www.rrbapply.gov.in"}


def manifest():
    with MANIFEST.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if (Counter(r["category"] for r in rows) != {k: 20 for k in ("UPSC", "SSC", "Railway", "Banking", "State")}
            or len({r["sha256"] for r in rows}) != 100):
        raise ValueError("Expected 20 distinct documents per category")
    for row in rows:
        if row["target"] not in ("primary", "supporting") or urlsplit(
            canonical_url(row["official_url"])
        ).hostname not in HOSTS:
            raise ValueError("Invalid development label or host")
    return rows


def inventory():
    files = {}
    for directory in (STORE, ROOT / "data/django-recruitment-pdfs", ROOT / "logs"):
        for path in directory.glob("*.pdf"):
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_PDF_BYTES:
                files[hashlib.sha256(path.read_bytes()).hexdigest()] = path
    return files


def fetch_missing(rows, files):
    STORE.mkdir(parents=True, exist_ok=True)
    with SafeHTTPClient() as client:
        for row in rows:
            digest = row["sha256"]
            if digest in files:
                continue
            link = row["official_url"]
            data = download_pdf(client, link, allowed_hosts={urlsplit(link).hostname})
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Publisher changed edition. Keep the reviewed digest.")
            path = STORE / (digest + ".pdf")
            with path.open("xb") as handle:
                handle.write(data)
            files[digest] = path


def run(rows, files):
    report = defaultdict(Counter)
    errors, facts = {}, {}
    for row in rows:
        digest = row["sha256"]
        counts = report[row["category"]]
        counts["documents"] += 1
        counts[row["target"]] += 1
        counts["previous_matches"] += int(row["previous"] == row["target"])
        if digest not in files:
            errors[digest] = "missing"
            continue
        raw = files[digest].read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Document changed during replay")
        try:
            # Isolate text routing and edition-specific parsing from grid/OCR choices.
            output = analyze(raw, table_pages=[])
        except (IngestionError, ValueError, RuntimeError) as exc:
            errors[digest] = type(exc).__name__
            continue
        if output["pages"] != int(row["pages"]) or not output["review_required"]:
            raise ValueError("Unexpected page count or missing review gate")
        counts["pages"] += output["pages"]
        predicted = "primary" if output["draft"] is not None else "supporting"
        counts["matches"] += int(predicted == row["target"])
        if predicted != row["target"]:
            errors[digest] = "predicted_" + predicted
        if row["printed_close_p1"]:
            counts["original_deadlines"] += 1
            actual = {f["value"] for f in output["scoped_facts"]
                      if f["field"] == "application_close" and f["page"] == 1}
            if actual == {row["printed_close_p1"]}:
                counts["deadline_matches"] += 1
            else:
                errors[digest] = "original_deadline"
        if output["scoped_facts"]:
            facts[digest] = output["scoped_facts"]
    return dict(development_only=True, categories=dict(report), exceptions=errors, scoped_facts=facts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-missing", action="store_true")
    args = parser.parse_args()
    rows, files = manifest(), inventory()
    if args.fetch_missing:
        fetch_missing(rows, files)
    result = run(rows, files)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["exceptions"]))
