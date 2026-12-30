"""Offline evidence and draft extraction. Never saves, approves or supersedes records."""
import hashlib
import io
import re
from types import SimpleNamespace

import pymupdf

from recruitment.ingestion.classifier import classify_document_type, supporting_kind
from recruitment.ingestion.extractor import extract_scoped_posts, scoped_cutoff, scoped_evidence
from recruitment.ingestion.pdf import extract_text

LABELS = {
    "age": r"\bage\b|born (?:on|between)|date of birth",
    "qualification": r"qualifications?|\bdegree\b|diploma",
    "experience": r"\bexperience\b|years? of service",
    "relaxation": r"relaxation|relaxable|age concession",
    "vacancies": r"vacanc|reservation|reserved for",
    "deadline": r"closing date|last date|extended (?:to|up to)",
}
TABLE = re.compile(r"\b(?:UR|EWS|OBC|vacancies|category|qualification|post code)\b", re.I)


def pinned(content, digest, pages):
    """Use the same approved source identities and edition-specific parsers as ingestion."""
    from recruitment.ingestion import (
        appsc_december, appsc_editions, core_evidence, ibps_prior, ibps_tables, ibps_xvi,
        railway_annexures, ssc_departmental, upsc_gazette,
    )
    from recruitment.models import Notification

    for cen, edition in railway_annexures.EDITIONS.items():
        if digest == edition[1]:
            boards = railway_annexures.extract(cen, content)
            return {"edition": cen, "boards": boards, "pages": list(edition[2:4]),
                    "total": sum(row["total"] for row in boards.values())}
    notice = Notification(content_hash=digest, raw_text="\f".join(pages))
    if digest in upsc_gazette.RULES:
        code = "UPSC_FEED"
        notice.url = upsc_gazette.RULES[digest][3]
    elif digest == ssc_departmental.DIGEST:
        code = "SSC_BOARD"
        notice.url = ssc_departmental.URL
    elif (digest == core_evidence.GROUP or digest in appsc_editions.EDITIONS
          or digest in appsc_december.ORIGINALS):
        code = "APPSC"
    elif digest in ibps_prior.EDITIONS or digest in ibps_tables.ORIGINALS or digest in ibps_xvi.ORIGINALS:
        code = "IBPS_CRP"
    else:
        return None
    roles = core_evidence.stage(notice, SimpleNamespace(source_code=code), pages, len(pages))
    fields = ("post_name", "vacancies", "age_min", "age_max", "required_degree",
              "required_branch", "experience", "gender_restriction", "state_restriction",
              "min_percentage", "source_page", "source_clause", "pathways")
    return {"edition": code, "posts": [{k: getattr(p, k) for k in fields} for p in roles],
            "last_date": notice.last_date, "age_cutoff_date": notice.age_cutoff_date}


def tables(page, alternate=None):
    # Keep null merged cells distinct from a printed zero. Never infer missing values.
    if alternate is not None:
        result = alternate.pages[page.number].find_tables()
    else:
        result = page.find_tables().tables
    return [{"box": list(table.bbox), "rows": table.extract(),
             "cells": [row.cells for row in table.rows]} for table in result]


def analyze(content, *, title="", ocr=None, table_pages=None, engine="native", max_ocr=5):
    """All boxes are page-local. OCR uses rendered (rotated) page coordinates."""
    from contextlib import ExitStack

    if engine not in ("native", "pdfplumber"):
        raise ValueError("Unknown table engine")
    native = extract_text(content, preserve_pages=True).split("\f")
    digest = hashlib.sha256(content).hexdigest()
    from recruitment.ingestion import supplements

    summary = next((note for code in ("SSC_BOARD", "APPSC", "IBPS_CRP")
                    if (note := supplements.summary(code, digest, native))), None)
    edition = None if summary else pinned(content, digest, native)
    issues, evidence, grids, recognized = [], [], {}, {}
    with ExitStack() as stack:
        doc = stack.enter_context(pymupdf.open(stream=content, filetype="pdf"))
        if len(native) != len(doc):
            raise ValueError("Ambiguous native page boundaries")
        alternate = None
        if engine == "pdfplumber":
            import pdfplumber

            alternate = stack.enter_context(pdfplumber.open(io.BytesIO(content)))
        attempts = 0
        table_attempts = 0
        for number, page in enumerate(doc, 1):
            text = native[number-1]
            blocks = [(b[4], list(b[:4]), "native") for b in page.get_text("blocks") if b[6] == 0]
            area = page.rect.get_area()
            image = any(pymupdf.Rect(i["bbox"]).get_area() > area * 0.18 for i in page.get_image_info())
            if image or len(text.strip()) < 40 or text.count("\ufffd") > 3:
                if ocr is None or attempts >= max_ocr:
                    issues.append([number, "ocr_required"])
                else:
                    attempts += 1
                    try:
                        scale = min(2.5, 2200 / max(page.rect.width, page.rect.height))
                        png = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes()
                        lines = [(s, [v / scale for v in box], "ocr") for s, box in ocr(png)]
                        if not lines:
                            raise ValueError("Empty OCR")
                        recognized[number] = [{"text": s, "box": box} for s, box, _ in lines]
                        blocks.extend(lines)
                        issues.append([number, "verify_ocr"])
                    except (RuntimeError, OSError, ValueError, ImportError):
                        issues.append([number, "ocr_failed"])
            for value, box, method in blocks:
                labels = [k for k, pattern in LABELS.items() if re.search(pattern, value, re.I)]
                if labels:
                    evidence.append(dict(page=number, box=box, method=method, labels=labels, text=value))
            selected = number in table_pages if table_pages is not None else TABLE.search(text)
            if selected:
                if table_attempts >= 12:
                    issues.append([number, "table_budget"])
                    continue
                table_attempts += 1
                try:
                    grids[number] = tables(page, alternate)
                    if not grids[number]:
                        issues.append([number, "no_grid"])
                except (ValueError, RuntimeError, IndexError, TypeError):
                    issues.append([number, "table_failed"])

    combined = "\f".join(
        page if len(page.strip()) >= 40 or i not in recognized
        else "\n".join(line["text"] for line in recognized[i]) for i, page in enumerate(native, 1)
    )
    kind = classify_document_type(title or " ".join(combined.split()[:24]))
    if summary:
        kind = "supplement"
    elif not edition:
        kind = supporting_kind(native) or kind
    if kind == "unsure":
        issues.append([1, "ambiguous_title"])
    if kind not in ("notification", "unsure"):
        issues.append([1, "resolve_parent_or_exclude"])
        edition = None
    elif edition is None:
        edition = {"edition": "generic", "age_cutoff_date": scoped_cutoff(combined),
                   "posts": [post.model_dump() for post in extract_scoped_posts(combined)]}
    facts = scoped_evidence(native) if edition else []
    if edition and edition["edition"] == "generic":
        deadlines = {x["value"] for x in facts if x["field"] == "application_close"}
        if len(deadlines) == 1:
            edition["last_date"] = deadlines.pop()
        elif deadlines:
            issues.append([None, "conflicting_application_dates"])
        if any(x["field"] == "age_range" for x in facts):
            # A scoped exception must not become a default across all role leads.
            for post in edition["posts"]:
                post.update(age_min=None, age_max=None)
            issues.append([None, "bind_age_clauses_to_roles"])
    return dict(scoped_facts=facts, sha256=digest, pages=len(native), kind=kind, review_required=True,
                draft=edition, supplement=summary, evidence=evidence, ocr=recognized, tables=grids,
                table_engine=engine, issues=issues)
