"""Page evidence for manual reconciliation, independent of candidate evaluation."""
from datetime import date, time
from copy import copy
import re

import pymupdf
from django.conf import settings

from recruitment.ingestion.http import IngestionError
from recruitment.ingestion import (
    appsc_december, appsc_editions, ibps_prior, ibps_tables, ibps_xvi, supplements, upsc_gazette,
)
from recruitment.models import Post
from recruitment.ingestion import ssc_departmental
from recruitment.validators import validate_pdf_content

GROUP = "7e34012885b4afbf6eaeb9c82c2664fb1621ace5f92d7fbc93e32554a8208ae4"
EXTENSION = "6a14e21e761453cc1ab3cb03e599094c26013a40d84d0d893ce59d74cad48bd0"
CSA = "a69692a3b8b6f13f7b62dd613c4bd57531c9c7303aa1900206ab53f3a92d742d"
PLACEHOLDER = "Document pending role and condition review"
JORHAT = "7f6874beb5bb69952e7263e9db972c51ce7dfe398cd966385e33c45045ac4223"
REVIEW_DRAFTS = {
    "IBPS_CRP": ibps_tables.ORIGINALS | ibps_xvi.ORIGINALS | ibps_prior.EDITIONS.keys(),
    "APPSC": appsc_december.ORIGINALS | appsc_editions.EDITIONS.keys(),
}


def review_drafts(notice):
    """Re-read earlier pending leads without overwriting staff work."""
    if not notice.source_id or notice.content_hash not in REVIEW_DRAFTS.get(notice.source.code, ()):
        return []
    pages = (notice.raw_text or "").split("\f")
    if notice.content_hash in appsc_editions.EDITIONS:
        return appsc_editions.stage(copy(notice), pages)
    if notice.content_hash in ibps_prior.EDITIONS:
        return ibps_prior.stage(copy(notice), pages)
    if notice.content_hash in ibps_tables.ORIGINALS:
        return ibps_tables.drafts(notice, pages)
    if notice.content_hash in appsc_december.ORIGINALS:
        return appsc_december.drafts(notice, pages)
    return [ibps_xvi.extract(notice, pages)]


# A match locates a passage. It does not assign that passage to a particular post.
FIELDS = {
    "number": r"(?:advertisement|notification|notice|advt|CEN|CRP)[. :\-]*(?:no\.?)?\s*[\w/-]*\d",
    "opening": r"commencement|opening date|registration starts|applications?.{0,70}\bfrom\b",
    "closing": r"closing date|last date|deadline|end date|up to .{0,12}(?:pm|p\.m)",
    "vacancies": r"vacanc(?:y|ies)|number of posts",
    "education": r"qualification|degree|graduat|diploma|matriculat",
    "experience": r"experience|years? of service",
    "age": r"\bage\b|born (?:before|after|between)",
    "relaxation": r"relaxation|upper age limit|concession",
    "nationality": r"nationality|citizen|national of",
    "domicile": r"domicile|local candidate|residen(?:t|ce)",
    "certifications": r"licen[cs]e|certificat|proficiency",
    "physical": r"physical (?:requirement|standard|test)|chest|height|vision standard",
    "selection": r"selection (?:process|procedure)|screening test|interview|examination scheme",
    "fees": r"\bfees?\b",
    "update": r"corrigend|revis|extend|extension|withdraw|cancel|amend|addendum|updated vacancies",
}
PATTERNS = {field: re.compile(pattern, re.I) for field, pattern in FIELDS.items()}


def read_pages(content):
    if not content:
        raise IngestionError("core_document_required")
    validate_pdf_content(content)
    pages, size = [], 0
    with pymupdf.open(stream=content, filetype="pdf") as document:
        total = document.page_count
        for index in range(min(200, total)):
            value = document[index].get_text("text")
            size += len(value)
            if size > settings.INGESTION_MAX_TEXT:
                break
            pages.append(value)
    return pages, total


def passages(pages):
    found = {}
    for number, page in enumerate(pages, 1):
        for field, pattern in PATTERNS.items():
            if len(found.get(field, [])) >= 3:
                continue
            match = pattern.search(page)
            if match:
                start = max(0, match.start() - 70)
                found.setdefault(field, []).append({
                    "page": number, "offset": start, "quote": page[start:match.end()+130]
                })
    return found


def review_delta(notice):
    """Report evidence differences, never infer repeal from absent passages."""
    old = notice.supersedes
    delta = {}
    for field in ("last_date", "closing_time", "age_cutoff_date", "apply_url"):
        before, after = getattr(old, field), getattr(notice, field)
        if before != after and after is not None:
            if field == "apply_url":
                delta["application_link_changed"] = True
            else:
                delta[field] = [str(before) if before is not None else None, str(after)]
    left = passages((old.raw_text or "").split("\f"))
    right = passages((notice.raw_text or "").split("\f"))
    delta["passages_to_review"] = sorted(k for k in right if left.get(k) != right[k])
    return delta


def generic_drafts(notice, pages, total, content):
    from recruitment.ingestion.classifier import supporting_kind
    from recruitment.ingestion.extractor import extract_scoped_posts, scoped_cutoff, scoped_evidence, table_drafts
    from recruitment.ingestion.ocr import recognize

    if not pages or supporting_kind(pages):
        return []
    texts = list(pages)
    grids, scanned = {}, set()
    if content and (settings.INGESTION_OCR or any("vacanc" in p.lower() for p in pages)):
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            attempts = tables = 0
            for i, text in enumerate(pages):
                try:
                    if not text.strip() and settings.INGESTION_OCR and attempts < 5:
                        attempts += 1
                        page = pdf[i]
                        scale = min(2.5, 2200 / max(page.rect.width, page.rect.height))
                        png = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes()
                        texts[i] = "\n".join(s for s, _ in recognize(png))[:30000]
                        scanned.add(i)
                    elif tables < 8 and "vacanc" in text.lower() and "qualification" in text.lower():
                        tables += 1
                        page = pdf[i]
                        grids[i] = [draft for table in page.find_tables().tables
                                    for draft in table_drafts(table.extract())]
                except (RuntimeError, ValueError, OSError, IndexError, TypeError):
                    continue
    if supporting_kind(texts):
        return []
    drafts = []
    for i, text in enumerate(texts):
        for draft in grids.get(i) or extract_scoped_posts(text, explicit_only=True):
            values = draft.model_dump()
            clause = values.pop("quoted_clause")
            if not clause or not any(values.get(k) is not None for k in (
                    "age_min", "age_max", "vacancies", "qualification_text", "experience", "min_percentage")):
                continue
            method = "OCR" if i in scanned else "Table" if grids.get(i) else "Text"
            if grids.get(i):
                # Use native evidence when the row is contiguous in reading order.
                cells = [cell for cell in clause.split(" | ") if cell]
                pattern = r"\s+".join(re.escape(word) for cell in cells for word in cell.split())
                if match := re.search(pattern, text):
                    clause = match[0]
            values.update(needs_review=True, confidence="low")
            drafts.append(Post(notification=notice, source_page=i+1, source_clause=clause,
                               description=f"{method} draft. Verify the role, other pages and common conditions.",
                               **values))
    if drafts and total == len(texts) and all(p.strip() for p in texts) and not scanned:
        deadlines = {f["value"] for f in scoped_evidence(texts) if f["field"] == "application_close"}
        if notice.last_date is None and len(deadlines) == 1:
            notice.last_date = date.fromisoformat(deadlines.pop())
        if notice.age_cutoff_date is None:
            notice.age_cutoff_date = scoped_cutoff("\n".join(texts))
    return drafts


def stage(notice, item, pages, total, *, content=None):
    """Prefer edition-specific parsers. All generic drafts require staff review."""
    if (item.source_code == "SSC_BOARD" and notice.url == ssc_departmental.URL
            and notice.content_hash == ssc_departmental.DIGEST):
        return ssc_departmental.stage(notice, pages)
    if (item.source_code == "UPSC_FEED" and notice.url.startswith("https://egazette.gov.in/")
            and notice.content_hash in upsc_gazette.RULES):
        return upsc_gazette.stage(notice, pages)
    if item.source_code == "APPSC" and notice.content_hash in appsc_editions.EDITIONS:
        return appsc_editions.stage(notice, pages)
    if item.source_code == "IBPS_CRP" and notice.content_hash in ibps_prior.EDITIONS:
        return ibps_prior.stage(notice, pages)
    if item.source_code == "APPSC" and notice.content_hash in appsc_december.ORIGINALS:
        return appsc_december.stage(notice, pages)
    if item.source_code == "IBPS_CRP" and notice.content_hash in ibps_tables.ORIGINALS:
        return ibps_tables.stage(notice, pages)
    if item.source_code == "IBPS_CRP" and notice.content_hash in ibps_xvi.ORIGINALS:
        post = ibps_xvi.extract(notice, pages)
        month = 8 if notice.content_hash == ibps_xvi.CLERK else 7
        notice.age_cutoff_date = date(2026, month, 1)
        notice.last_date = date(2026, month, 21)
        return [post]
    evidence = passages(pages)
    header = f"{total} pages. Inspected {len(pages)}. "
    if label := supplements.summary(item.source_code, notice.content_hash, pages):
        header += label + " "
    missing = ", ".join(sorted(FIELDS.keys() - evidence.keys()))
    header += "Unconfirmed passages: " + (missing or "none") + ". Verify applicability per post."
    if not any(p.strip() for p in pages):
        header += " No extractable text. Inspect the scanned pages manually."
    if len(pages) != total:
        header += " Incomplete extraction."
    if item.source_code == "BOB" and notice.content_hash == JORHAT:
        notice.last_date = date(2026, 12, 27)
        return [Post(notification=notice, post_name="Financial Literacy Counsellor",
                     description="Contract at Chumukedima, Nagaland. Offline receipt by 27 December "
                                 "at the Jorhat office (p. 1). Age at application, no common cutoff. "
                                 "Review the document's distribution marking before publication.",
                     age_max=64, source_page=2, source_clause=pages[1],
                     qualification_text="Recognized graduate degree, local language, teaching and "
                                        "computer skills. Verify the relevant experience route on p. 2.",
                     needs_review=True, confidence="medium")]
    if item.source_code == "APPSC" and notice.content_hash == GROUP:
        notice.last_date = date(2026, 12, 11)
        notice.closing_time = time(23, 59)
        notice.published_on = date(2026, 11, 10)
        notice.age_cutoff_date = date(2026, 7, 1)
        from recruitment.ingestion.appsc_group import group_posts
        return group_posts(notice, pages)
    if item.source_code == "APPSC" and notice.content_hash == EXTENSION:
        notice.status = "corrigendum"
        notice.last_date = date(2026, 12, 21)
        notice.closing_time = time(23, 59)
        notice.published_on = date(2026, 12, 11)
        header += " Group II 37/2026 deadline extension only. Reconcile with original terms."
    if item.source_code == "IBPS_CRP" and notice.content_hash == CSA:
        notice.status = "corrigendum"
        notice.published_on = date(2026, 12, 23)
        header += " CRP CSA XVI indicative vacancy revision. Reconcile Annexure I by bank and area."
    if not label and notice.status != "corrigendum":
        drafts = generic_drafts(notice, pages, total, content)
        if drafts:
            return drafts
    quotes = "\n\n".join(f"{field} · p. {hit['page']} · offset {hit['offset']}\n{hit['quote']}"
                         for field, hits in evidence.items() for hit in hits)
    return [Post(notification=notice, post_name=PLACEHOLDER, description=header,
                 source_clause=quotes or None, needs_review=True, confidence="low")]
