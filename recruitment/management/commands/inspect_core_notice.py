"""Inspect a lawfully held recruitment PDF without network, user or DB writes."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from recruitment.core import REGISTRY
from recruitment.ingestion.core_evidence import FIELDS, PLACEHOLDER, passages
from recruitment.ingestion.supplements import summary
from recruitment.ingestion.http import IngestionError, canonical_url
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.base import ScrapedItem
from recruitment.ingestion.scrapers.core import document_path
from recruitment.validators import MAX_PDF_BYTES


def inspect(source, url, title, content):
    url = canonical_url(url)
    parsed = urlsplit(url)
    if (parsed.hostname not in REGISTRY[source].documents
            or not document_path(source, parsed.path) or not title.strip()):
        raise IngestionError("unverified_document")
    notice, posts = prepare_item(ScrapedItem(
        title=title, source_code=source, url=url, pdf_url=url,
    ), content)
    pages = (notice.raw_text or "").split("\f")
    evidence = passages(pages)
    return {
        "review_only": True, "provenance": "operator supplied, origin not independently verified",
        "source": source, "document": url.split("?")[0], "sha256": notice.content_hash,
        "title": notice.title, "pages_read": len(pages),
        "supplement": summary(source, notice.content_hash, pages),
        "published": notice.published_on, "original_close": notice.last_date,
        "closing_time_ist": notice.closing_time, "age_cutoff": notice.age_cutoff_date,
        "unlocated": sorted(FIELDS.keys() - evidence.keys()), "passages": evidence,
        "drafts": [{
            "name": p.post_name, "age_min": p.age_min, "age_max": p.age_max,
            "needs_review": p.needs_review, "confidence": p.confidence,
            "required_degree": p.required_degree, "min_percentage": p.min_percentage,
            "vacancies": p.vacancies, "description": p.description,
            "page": p.source_page, "clause": p.source_clause, "pathways": p.pathways,
        } for p in posts if p.post_name != PLACEHOLDER],
    }


class Command(BaseCommand):
    help = "Review a local official PDF. No publication, ingestion, network or monitoring credit."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("source", choices=sorted(REGISTRY))
        parser.add_argument("pdf", type=Path)
        parser.add_argument("--url", required=True)
        parser.add_argument("--title", required=True)

    def handle(self, source, pdf, url, title, **options):
        try:
            if not pdf.is_file() or pdf.stat().st_size > MAX_PDF_BYTES:
                raise CommandError("Expected a regular PDF within the size limit.")
            with pdf.open("rb") as f:
                result = inspect(source, url, title, f.read(MAX_PDF_BYTES + 1))
        except (IngestionError, ValidationError, OSError, RuntimeError, ValueError) as exc:
            raise CommandError("Cannot verify supplied evidence. Check source, URL and file.") from exc
        return json.dumps(result, indent=2, default=str)
