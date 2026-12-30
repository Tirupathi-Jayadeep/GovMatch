"""Second-reader development checks. No use of golden answers or candidate records."""
import hashlib
import json
import re
from collections import Counter
from datetime import datetime

import pypdfium2

from benchmark_notifications import inventory, manifest
from recruitment.ingestion.extractor import scoped_evidence
from recruitment.ingestion.hybrid import pinned
from recruitment.ingestion.pdf import extract_text


def physical_pages(raw):
    with pypdfium2.PdfDocument(raw) as document:
        for i in range(len(document)):
            page = document[i]
            text = page.get_textpage()
            try:
                yield " ".join(text.get_text_bounded().split())
            finally:
                text.close()
                page.close()


def reference_date(category, text):
    # Independent layout anchors. Never borrow a date from another page.
    if category == "UPSC":
        match = re.search(r"New Delhi, the (\d+)\w* (\w+),\s*(\d{4})", text)
        if match:
            return datetime.strptime(" ".join(match.groups()), "%d %B %Y").date().isoformat()
        return None
    pattern = {
        "Banking": r"registration.{0,100}?\bto ",
        "State": r"psc\.ap\.gov\.in[./ ]*from [\d./-]+ to ",
        "SSC": r"receipt of online applications\s*",
        "Railway": r"closing date[^0-9]{0,80}",
    }[category]
    match = re.search(pattern + r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", text, re.I)
    if match:
        return datetime.strptime("-".join(match.groups()), "%d-%m-%Y").date().isoformat()
    return None


def role_checks(category, pages, draft):
    posts = draft.get("posts", [])
    if category == "SSC" and draft["edition"] == "SSC_BOARD":
        for token, code in (("DoPT", "CSSS"), ("Railways", "RBSS"), ("AFHQ", "AFHQ"),
                            ("External Affairs", "IFS"), ("ECI", "ECI"), ("CVC", "CVC")):
            hit = re.search(re.escape(token) + r"\) \d+ \d+ \d+ (\d+)\b", pages[1])
            actual = [p["vacancies"] for p in posts if p["post_name"].startswith(code + " ")]
            yield 2, code + "_seats", int(hit[1]) if hit else None, actual
    if category == "Banking" and "Minimum:" in pages[5]:
        hit = re.search(r"Minimum:\s*(\d+) years Maximum:\s*(\d+) years", pages[5])
        for idx, field in enumerate(("age_min", "age_max"), 1):
            yield 6, field, int(hit[idx]) if hit else None, list(dict.fromkeys(p[field] for p in posts))
    if category == "State" and "FOREST BEAT OFFICER" in pages[0]:
        hit = re.search(r"Forest Beat Officer in A\.P\. Forest Subordinate Service (\d+) (\d+)[-–](\d+)", pages[0])
        for idx, field in enumerate(("vacancies", "age_min", "age_max"), 1):
            yield 1, field, int(hit[idx]) if hit else None, [p[field] for p in posts]
    if category == "UPSC" and "Central Bureau of Investigation" in pages[14] and posts:
        hit = re.search(r"completed (\d+) years of regular service", pages[14])
        routes = posts[0]["pathways"]["routes"]
        yield 15, "regular_service_years", int(hit[1]) if hit else None, list(
            dict.fromkeys(r.get("years") for r in routes))
    if category == "Railway" and draft["edition"] == "05/2026":
        nursing = pages[33].partition("RANCHI 1 NURSING SUPERINTENDENT")[2].partition("5 PHARMACIST")[0]
        hit = re.search(r"7 SER ((?:\d+ ){14}\d+)", nursing)
        row = draft["boards"]["RANCHI"]["posts"]["1"]["SER"]
        for idx, field in enumerate(("UR", "SC", "ST", "OBC", "EWS", "total", "ExSM", "VI", "LD",
                                     "HI", "MD", "backlog_VI", "backlog_LD", "backlog_HI", "backlog_MD")):
            yield 34, "SER_nursing_" + field, int(hit[1].split()[idx]) if hit else None, [row[field]]


def check(row, raw):
    digest, category = row["sha256"], row["category"]
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Source mismatch")
    # Derive the date before running GovMatch. Keep physical page numbers in the comparison.
    pages = list(physical_pages(raw))
    if len(pages) != int(row["pages"]):
        raise ValueError("Page count mismatch")
    index = 4 if category == "Railway" else 1
    field = "application_close"
    if category == "UPSC":
        field = "notification_date"
        index = next((n for n, text in enumerate(pages, 1) if reference_date(category, text)), None)
    expected = reference_date(category, pages[index-1]) if index else None
    native = extract_text(raw, preserve_pages=True).split("\f")
    actual = [f["value"] for f in scoped_evidence(native) if f["page"] == index and f["field"] == field]
    yield index, field, expected, actual
    draft = pinned(raw, digest, native)
    if draft:
        yield from role_checks(category, pages, draft)


def run():
    files = inventory()
    checks, totals = [], Counter()
    for row in manifest():
        if row["target"] != "primary":
            continue
        digest = row["sha256"]
        for page, field, reference, values in check(row, files[digest].read_bytes()):
            status = "unreadable" if reference is None else "agree" if values == [reference] else "review"
            totals[status] += 1
            checks.append(dict(category=row["category"], sha256=digest, page=page,
                               field=field, pdfium=reference, govmatch=values, status=status))
    expected = {"UPSC": 21, "Banking": 21, "Railway": 21, "State": 22, "SSC": 9}
    if Counter(c["category"] for c in checks) != expected or len({c["sha256"] for c in checks}) != 57:
        raise ValueError("Field coverage changed. Inspect source anchors before accepting a replay.")
    return dict(development_only=True, independently_approved=False, counts=totals, checks=checks)


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2))
    raise SystemExit(any(c["status"] != "agree" for c in report["checks"]))
