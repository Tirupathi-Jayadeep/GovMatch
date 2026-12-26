"""Recruitment-only URL and private PDF validation; no network access."""

import math
import re
from pathlib import Path
from urllib.parse import urlsplit

import pymupdf
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

MAX_PDF_BYTES = 50 * 1024 * 1024
ACTIVE_PDF_NAMES = re.compile(
    r"/(?:JavaScript|JS|Launch|RichMedia|EmbeddedFile|EmbeddedFiles|SubmitForm|GoToE|ImportData|XFA)\b"
)


def validate_official_url(value):
    """Preserve the original government's domain policy, rejecting URL credentials."""
    URLValidator(schemes=["http", "https"])(value)
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower()
        if (
            parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 80, 443)
            or any(ord(char) < 33 for char in value)
            or "\\" in value
            or not (
                host.endswith((".gov.in", ".nic.in"))
                or (host == "ibpsreg.ibps.in" and parsed.scheme == "https"
                    and not parsed.query and not parsed.fragment and re.fullmatch(
                        r"/(?:robots\.txt|sbi[a-z0-9]{4,20}/(?:index\.php)?)", parsed.path))
                or host in {"ibps.in", "www.ibps.in", "ibpsonline.ibps.in", "apply.tnpscexams.in",
                            "sbi.bank.in", "bankofbaroda.bank.in"}
            )
        ):
            raise ValueError
    except ValueError as exc:
        raise ValidationError("Use a supported official government, NIC or banking URL.") from exc


def safe_official_url(value):
    if not value:
        return ""
    try:
        validate_official_url(value)
    except ValidationError:
        return ""
    return value


def pdf_location(value):
    """Resolve only relative PDF names within the separate Django PDF directory."""
    root = Path(settings.RECRUITMENT_PDF_ROOT).resolve()
    relative = Path(value or "")
    if not value or relative.is_absolute() or ".." in relative.parts:
        raise ValidationError("Invalid recruitment PDF reference.")
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or candidate.suffix.lower() != ".pdf":
        raise ValidationError("Invalid recruitment PDF reference.")
    return candidate


def validate_pdf_content(content):
    if not content.startswith(b"%PDF-") or len(content) > MAX_PDF_BYTES:
        raise ValidationError("Provide a valid PDF of at most 50 MiB.")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.is_encrypted or document.page_count < 1:
                raise ValueError
            # Inspect parsed objects, including compressed/escaped PDF names, rather
            # than trusting a filename, content type or raw-byte substring check.
            if document.embfile_count() or any(
                ACTIVE_PDF_NAMES.search(document.xref_object(xref))
                for xref in range(1, document.xref_length())
            ):
                raise ValueError
    except Exception as exc:
        raise ValidationError(
            "The PDF is damaged, empty, password protected or contains active content/attachments."
        ) from exc


def validate_post_numbers(post):
    errors = {}
    for field in ("vacancies", "age_min", "age_max"):
        value = getattr(post, field)
        if value is not None and value < 0:
            errors[field] = "Must be zero or greater."
    if post.source_page is not None and post.source_page < 1:
        errors["source_page"] = "Page numbers start at one."
    if post.age_min is not None and post.age_max is not None and post.age_min > post.age_max:
        errors["age_max"] = "Maximum age must be at least the minimum age."
    if post.min_percentage is not None and (
        not math.isfinite(post.min_percentage) or not 0 <= post.min_percentage <= 100
    ):
        errors["min_percentage"] = "Percentage must be between 0 and 100."
    if errors:
        raise ValidationError(errors)
