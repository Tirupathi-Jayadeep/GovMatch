"""GovMatch Ingestion Document Classifier and URL Filter (Finding D8).

Classifies documents into:
- notification: Official job recruitment announcement.
- corrigendum: Official amendment, date extension, or vacancy revision.
- result: Examination results, cut-off marks, or final merit lists (non-recruitment).
- admit_card: Exam hall tickets or interview call letters (non-recruitment).
"""

import re
from urllib.parse import urlparse

# Controlled official domain allow-lists (Finding D7, D8)
OFFICIAL_DOMAINS = {
    "ssc.gov.in",
    "ibps.in",
    "www.ibps.in",
    "ibpsonline.ibps.in",
    "rrbapply.gov.in",
    "www.rrbapply.gov.in",
    "rrbcdg.gov.in",
    "www.rrbcdg.gov.in",
    "tnpsc.gov.in",
    "www.tnpsc.gov.in",
    "upsc.gov.in",
    "www.upsc.gov.in",
}


def is_allowed_domain(url: str) -> bool:
    """Validate whether URL belongs to trusted official government recruitment domains."""
    if not url:
        return False
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = (parsed.hostname or "").lower()
        if not hostname:
            return False

        if hostname in OFFICIAL_DOMAINS:
            return True

        # Allow genuine Indian government second-level domains
        if hostname.endswith(".gov.in") or hostname.endswith(".nic.in"):
            return True

        return False
    except Exception:
        return False


def classify_document_type(title: str, url: str = "") -> str:
    """Classify recruitment documents based on title and URL patterns (Finding D8)."""
    text = f"{title} {url}".lower()

    # Results & scorecards
    if re.search(r"\b(results?|marks?|cut[\s-]?off|score[\s-]?card|merit[\s-]?list|selected\s+candidates|answer\s+key)\b", text):
        return "result"

    # Admit cards & call letters
    if re.search(r"\b(admit[\s-]?card|hall[\s-]?ticket|call[\s-]?letter|e[\s-]?admit)\b", text):
        return "admit_card"

    # Corrigendum & revisions
    if re.search(r"\b(corrigendum|addendum|amendment|extension|errata|revised\s+date|cancellation)\b", text):
        return "corrigendum"

    # Standard recruitment notification
    return "notification"

