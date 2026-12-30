"""Local development replay. Does not write to PostgreSQL or approve benchmark labels."""
# ruff: noqa: E402  # Initialize Django before importing the source adapters.
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from recruitment.ingestion import railway_annexures, ssc_departmental, upsc_gazette
from recruitment.ingestion.amendments import RURAL_PARENTS, deadline_patch
from recruitment.ingestion.hybrid import analyze
from recruitment.ingestion.ocr import recognize
from recruitment.ingestion.pdf import extract_text
from recruitment.validators import MAX_PDF_BYTES

# Development inputs and regression expectations only. Exclude these families from holdout.
CATEGORIES = {
    "UPSC": (upsc_gazette.CDS, 5),
    "SSC": (ssc_departmental.DIGEST, 6),
    "Railway": (railway_annexures.EDITIONS["06/2026"][1], 0),
    "Banking": ("b8da28e01e2e43704eea9e68cf6287b0c46e2a83857061fa314c5f8accb3eccb", 10),
    "State": ("b94f0fbc6f705477846727ea9e475c8bb859a72133726423c8c5d65dc4a25a2d", 1),
}
SCAN = "867a75064d3db344f7e6261f874c884dc30e4010f631e86ea94457ad51108edb"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replay(files, engine, ocr):
    report = {}
    for category, (digest, count) in CATEGORIES.items():
        raw = files[digest].read_bytes()
        result = analyze(raw, ocr=recognize if ocr else None, max_ocr=15,
                         table_pages=[1, 2, 5, *range(31, 38)], engine=engine)
        if ocr:
            require(not any(issue in {"ocr_failed", "ocr_required"} for _, issue in result["issues"]),
                    category + " incomplete OCR")
        draft = result["draft"]
        require(result["sha256"] == digest and draft and draft["edition"] != "generic", category)
        posts = draft.get("posts", [])
        require(len(posts) == count, category + " role count")
        pages = extract_text(raw, preserve_pages=True).split("\f")
        for post in posts:
            page = post["source_page"]
            clause = " ".join((post["source_clause"] or "").split())
            require(page and 1 <= page <= len(pages) and clause and
                    clause in " ".join(pages[page-1].split()), category + " quotation")
        if category == "Railway":
            require(len(draft["boards"]) == 21 and draft["total"] == 3548, "Railway allocation")
        if category == "State":
            post, = posts
            require((post["vacancies"], post["age_min"], post["age_max"]) == (1, 18, 44), "APPSC")
        report[category] = dict(pages=len(pages), cited_roles=count, boards=len(draft.get("boards", {})),
                                grids=sum(map(len, result["tables"].values())),
                                ocr_pages=len(result["ocr"]),
                                ocr_flags=sum(reason == "ocr_required" for _, reason in result["issues"]))
    for change, (parent, year) in RURAL_PARENTS.items():
        patch = deadline_patch(files[parent].read_bytes(), files[change].read_bytes())
        require(set(patch["changes"]) == {"last_date"}, "Extension scope")
        report[f"IBPS {year}"] = patch["changes"]
    if ocr:
        result = analyze(files[SCAN].read_bytes(), ocr=recognize)
        require(result["sha256"] == SCAN and len(result["ocr"]) == 3, "Scan coverage")
        first = " ".join(line["text"] for line in result["ocr"][1]).casefold()
        report["scan"] = {key: key in first for key in ("qualification", "experience", "age limit")}
        require(all(report["scan"].values()), "Missing OCR evidence")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["native", "pdfplumber"], default="native")
    parser.add_argument("--ocr", action="store_true")
    args = parser.parse_args()
    files = {}
    for folder in ("data/django-recruitment-pdfs", "logs", "research/r16/phase-0.5/sources"):
        for path in (ROOT / folder).glob("*.pdf"):
            if path.is_file() and path.stat().st_size <= MAX_PDF_BYTES:
                files[hashlib.sha256(path.read_bytes()).hexdigest()] = path
    try:
        print(json.dumps(replay(files, args.engine, args.ocr), indent=2, default=str))
    except KeyError as exc:
        parser.error(f"Missing development input or field {exc}")
