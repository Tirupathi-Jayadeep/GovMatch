"""Read-only recovery queue for migrated notices, separate from publication."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

import pymupdf
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from recruitment.models import LegacyImportRecord, Notification
from recruitment.validators import MAX_PDF_BYTES, pdf_location


ACTIONS = {
    "seed_match": "Exclude demo terms. Rediscover a genuine circular from the issuer.",
    "directory": "Monitor the index. Follow links to individual circulars.",
    "missing_document": "Recover the actual PDF and verify its cycle. Ignore generated text.",
    "evidence_conflict": "Investigate changed or unavailable evidence before use.",
    "amendment": "Reconcile with the parent and later changes. Never offer as a standalone job.",
    "past_window": "Check for extensions and reopening before treating as historical.",
    "verify_window": "Prioritize verification of registration dates, posts and amendments.",
    "unknown": "Find an independently verified issuer document.",
}
DATE = r"(\d{1,2}\.\d{1,2}\.\d{4})"
DATES = DATE + r" +to +" + DATE
REGISTRATION = re.compile(
    r"on-?line registration (?:including|of application|by candidates|& payment)[^0-9]{0,125}"
    + DATES + r"(?: +" + DATES + r")?", re.I,
)
CYCLE = re.compile(
    r"\b(?:CRP[\s_-]*)?(RRBS?|CSA|CLERKS)(?:\(Customer Service Associates\))?"
    r"[\s_–-]+(XVI|XV|XIV|XIII|XII|XI|X|IX)(?![a-z0-9])", re.I,
)


def windows(text):
    """Return observed registration ranges only. Never select a definitive deadline."""
    found = []
    for match in REGISTRATION.finditer(" ".join(text.split())):
        dates = match.groups()
        for pair in [dates[:2], dates[2:]]:
            if pair[0]:
                start, end = (datetime.strptime(v, "%d.%m.%Y").date() for v in pair)
                if end < start:
                    raise ValueError("Reversed dates")
                found.append((start.isoformat(), end.isoformat()))
    return sorted(set(found))


def cycle_hint(label):
    cycles = set()
    for family, roman in CYCLE.findall(label):
        family = "RRB" if family.upper().startswith("RRB") else "CSA/Clerks"
        cycles.add(f"{family} {roman.upper()}")
    return next(iter(cycles)) if len(cycles) == 1 else None


def classify(notice, seeds, hashes, today):
    url = notice.url
    text = notice.raw_text or ""
    base = {"id": notice.pk, "registration_ranges": [], "cycle_hint": None}
    if not text and not notice.pdf_path and url in seeds:
        return dict(base, action="seed_match")
    if text and hashlib.sha256(text.encode()).hexdigest() != notice.content_hash:
        return dict(base, action="evidence_conflict")
    if url.startswith("https://www.ibps.in/index.php/"):
        return dict(base, action="directory")
    if not url.startswith("https://www.ibps.in/wp-content/uploads/"):
        return dict(base, action="unknown")
    base["cycle_hint"] = cycle_hint(notice.title + " " + url.rsplit("/", 1)[-1])
    if not notice.pdf_path:
        return dict(base, action="missing_document")
    try:
        path = pdf_location(notice.pdf_path)
        if path.stat().st_size > MAX_PDF_BYTES:
            raise ValueError
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes.get(url):
            raise ValueError
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            body = " ".join(doc[i].get_text() for i in range(min(len(doc), 25)))
            if not body.strip():
                raise ValueError
        ranges = windows(body)
        mentions = re.findall(r"last date of online registration i\.e\. " + DATE,
                              " ".join(body.split()), re.I)
        last_dates = sorted({datetime.strptime(v, "%d.%m.%Y").date().isoformat()
                             for v in mentions})
    except (OSError, RuntimeError, ValidationError, ValueError):
        return dict(base, action="evidence_conflict")
    base.update(registration_ranges=ranges, matched_pdf=True, last_date_mentions=last_dates)
    if re.search(r"corrigendum|updated vacancies|withdrawal|supplementary|^notice dated",
                 notice.title, re.I):
        return dict(base, action="amendment")
    ends = [end for _, end in ranges] + last_dates
    if ends and max(ends) < today.isoformat():
        return dict(base, action="past_window")
    return dict(base, action="verify_window")


class Command(BaseCommand):
    help = "Group pending imported notices for evidence recovery without modifying records."

    def add_arguments(self, parser):
        parser.add_argument("--details", action="store_true")

    def handle(self, *args, **options):
        docs = Path(settings.BASE_DIR) / "docs"
        try:
            source = (docs / "legacy-reference/app/seed.py.txt").read_text(encoding="utf-8")
            seeds = set(re.findall(r'^\s*url="(https://[^"]+)"', source, re.M))
            snapshot = json.loads((docs / "django-phase11-official-links.json").read_bytes())
            hashes = {r["url"]: r["content_sha256"] for r in snapshot
                      if r.get("matches_retained_pdf") and r.get("pdf_signature")}
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            raise CommandError("Unavailable legacy audit references.") from exc
        mapped = LegacyImportRecord.objects.filter(
            target_model="recruitment.Notification", run__state="complete"
        ).values("target_id")
        notices = Notification.objects.filter(pk__in=mapped, review_state="pending").order_by("pk")
        rows, duplicates, cycles = [], defaultdict(list), defaultdict(list)
        today = timezone.localdate()
        for n in notices.iterator(chunk_size=20):
            row = classify(n, seeds, hashes, today)
            if row["action"] == "directory":
                duplicates[n.url.rstrip("/")].append(n.pk)
            if row["cycle_hint"]:
                cycles[row["cycle_hint"]].append(n.pk)
            rows.append(row)
        summary = {
            "as_of": today.isoformat(), "pending": len(rows), "actions": ACTIONS,
            "counts": Counter(r["action"] for r in rows),
            "pdf_matches": sum(bool(r.get("matched_pdf")) for r in rows),
            "possible_directory_duplicates": [v for v in duplicates.values() if len(v) > 1],
            "possible_cycles": cycles,
        }
        if options["details"]:
            summary["notices"] = rows
        self.stdout.write(json.dumps(summary, sort_keys=True))
