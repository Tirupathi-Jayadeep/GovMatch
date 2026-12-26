"""Download validation, private immutable storage and bounded PyMuPDF extraction."""

import uuid

import pymupdf
from django.conf import settings

from recruitment.validators import MAX_PDF_BYTES, pdf_location, validate_pdf_content


def download_pdf(client, url, *, allowed_hosts=None):
    response = client.get(url, max_bytes=MAX_PDF_BYTES)
    if allowed_hosts is not None:
        from urllib.parse import urlsplit
        from recruitment.ingestion.http import IngestionError

        if urlsplit(str(response.url)).hostname not in allowed_hosts:
            raise IngestionError("document_origin_changed")
    content = response.content
    validate_pdf_content(content)
    return content


def extract_text(content):
    validate_pdf_content(content)
    with pymupdf.open(stream=content, filetype="pdf") as document:
        parts = []
        for index in range(min(25, document.page_count)):
            parts.append(document[index].get_text("text"))
            if sum(map(len, parts)) > settings.INGESTION_MAX_TEXT:
                from recruitment.ingestion.http import IngestionError

                raise IngestionError("text_too_large")
    return "\n\n".join(parts).strip()


def store_pdf(content):
    validate_pdf_content(content)
    name = f"ingested-{uuid.uuid4().hex}.pdf"
    path = pdf_location(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with path.open("xb") as handle:
            created = True
            handle.write(content)
    except OSError:
        if created:
            path.unlink(missing_ok=True)
        raise
    return name
