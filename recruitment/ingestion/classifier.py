import re


def classify_document_type(title: str, url: str = "") -> str:
    """Classify recruitment documents based on title and URL patterns (Finding D8)."""
    text = f"{title} {url}".lower()

    # Results & scorecards
    if re.search(
        r"\b(results?|marks?|cut[\s-]?off|score[\s-]?card|merit[\s-]?list|selected\s+candidates|answer\s+key)\b",
        text,
    ):
        return "result"

    # Admit cards & call letters
    if re.search(r"\b(admit[\s-]?card|hall[\s-]?ticket|call[\s-]?letter|e[\s-]?admit)\b", text):
        return "admit_card"

    # Corrigendum & revisions
    if re.search(
        r"\b(corrigendum|addendum|amendment|extension|errata|revised\s+date|cancellation)\b", text
    ):
        return "corrigendum"

    # Standard recruitment notification
    return "notification"
