"""Shared review diagnostics. Publication rechecks the actual PDF under lock."""

import hashlib
import re

from django.core.exceptions import ValidationError

from recruitment.core import REGISTRY
from recruitment.models import LegacyImportRecord
from recruitment.validators import MAX_PDF_BYTES, pdf_location


def readiness(notice, posts, *, verify_file=False):
    blockers, warnings = [], []
    if notice.content_hash and notice.status != "cancelled":
        from recruitment.ingestion.district_evidence import publication_blocker

        if reason := publication_blocker(notice.content_hash):
            blockers.append(reason)
    if notice.source_id and notice.ingested_by == "scraper" and notice.status != "cancelled":
        from recruitment.ingestion.core_evidence import GROUP, PLACEHOLDER, EXTENSION, CSA, JORHAT

        if notice.source.code in REGISTRY:
            if notice.content_hash == JORHAT:
                blockers.append("Confirm the bank's distribution marking and offline instructions.")
            if not notice.pdf_path or not notice.raw_text or not notice.raw_text.strip():
                blockers.append("Verify the original document and extract its text before review.")
            from recruitment.ingestion.core_evidence import REVIEW_DRAFTS
            from recruitment.ingestion.upsc_gazette import RULES
            from recruitment.ingestion.ssc_departmental import DIGEST

            if notice.content_hash == DIGEST:
                blockers.append("Reconcile the AFHQ cutoff, CSSS relief and printed-copy deadlines.")

            if notice.content_hash in RULES:
                blockers.append("Check the commission notice, application instructions and latest amendments.")

            if (notice.content_hash in (GROUP, EXTENSION, CSA)
                    or notice.content_hash in REVIEW_DRAFTS.get(notice.source.code, ())):
                blockers.append("Partial transcription or update. Reconcile the full role list and revisions.")
            if any(p.post_name == PLACEHOLDER or not p.source_clause or not p.source_page for p in posts):
                blockers.append("Replace document leads with individually evidenced roles and page references.")
            else:
                pages = [" ".join(page.split()) for page in (notice.raw_text or "").split("\f")]
                for post in posts:
                    clause = " ".join(post.source_clause.split())
                    if (not clause or not 1 <= post.source_page <= len(pages)
                            or clause not in pages[post.source_page - 1]):
                        blockers.append("A role's quoted requirement does not match its cited page.")
                        break
            from eligibility.pathways import valid_pathways

            if any(not valid_pathways(p.pathways) for p in posts):
                blockers.append("Review qualification routes and all common conditions before publication.")
            if not notice.last_date or not notice.apply_url:
                blockers.append("Verify the closing date and official application instructions.")
    if notice.awaiting_publication():
        blockers.append("The listed publication date is in the future. Check the date before approval.")
    if not posts:
        blockers.append("No individual posts.")
    if any(isinstance(p.pathways, dict) and "age_references" in p.pathways for p in posts):
        if notice.age_cutoff_date:
            blockers.append("Resolve competing age dates before setting one cutoff.")
        warnings.append("Conflicting age dates. Keep age comparisons conditional.")
    if any(p.needs_review or p.confidence != "high" for p in posts):
        blockers.append("Verify every post before approving the notification.")
    if any(p.post_name in {
        "District recruitment — verify individual posts",
        "Recruitment post — details require review",
    } for p in posts):
        blockers.append("Replace the listing placeholder with verified individual posts.")
    if not notice.is_current or any(r.review_state != "rejected" for r in notice.revisions.all()):
        blockers.append("A newer version exists. Resolve the newer notice before publication.")
    if notice.status == "error" or not notice.official_link:
        blockers.append("Resolve the source error or invalid official link.")
    if "ssc.gov.in/" in notice.url.lower() and re.search(
        r"phase[ _–/-]*(xiv|14)\b", (notice.title + " " + notice.url).replace("_", " "), re.I
    ) and notice.status != "cancelled":
        blockers.append("Reconcile SSC Phase XIV post codes, cancellations and exact birth-date "
                        "windows before enabling decisions. Flat age limits are insufficient.")
    legacy = getattr(notice, "has_legacy_evidence", None)
    if legacy is None:
        legacy = bool(notice.pk and LegacyImportRecord.objects.filter(
            target_model="recruitment.Notification", target_id=notice.pk,
        ).exists())
    if legacy:
        blockers.append("Historical import. Re-establish current terms in a fresh official record.")
        # The legacy importer hashed raw UTF-8 text, never PDF bytes.
        if notice.raw_text and hashlib.sha256(notice.raw_text.encode()).hexdigest() != notice.content_hash:
            blockers.append("Imported text differs from its original evidence.")
        warnings.append("Legacy evidence. Verify the original source and PDF independently.")
    if verify_file and notice.ingested_by == "scraper" and notice.pdf_path:
        try:
            path = pdf_location(notice.pdf_path)
            if path.stat().st_size > MAX_PDF_BYTES:
                raise ValueError
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if not legacy and actual != notice.content_hash:
                blockers.append("Stored PDF differs from the ingested version.")
            elif not legacy and notice.source_id and notice.status != "cancelled":
                from recruitment.ingestion.core_evidence import read_pages
                from recruitment.ingestion.http import IngestionError

                if notice.source.code in REGISTRY:
                    try:
                        pages, count = read_pages(path.read_bytes())
                        if len(pages) != count or "\f".join(pages) != notice.raw_text:
                            blockers.append("Stored page evidence differs or extraction was incomplete.")
                    except (IngestionError, RuntimeError):
                        blockers.append("Could not reproduce the original page evidence.")
        except (ValidationError, ValueError, OSError):
            blockers.append("Stored PDF unavailable for verification.")
    if not legacy and notice.ingested_by == "scraper" and not notice.pdf_path and notice.raw_text:
        blockers.append("The source PDF is missing.")
    if not notice.last_date:
        warnings.append("Application deadline unconfirmed.")
    if not notice.age_cutoff_date:
        warnings.append("Age cutoff unconfirmed.")
    if any(p.pathways for p in posts):
        warnings.append("Qualification routes require individual verification.")
    if any(not (p.required_degree or p.qualification_text or p.pathways) for p in posts):
        warnings.append("Missing education evidence.")
    return {"blockers": blockers, "warnings": warnings}
