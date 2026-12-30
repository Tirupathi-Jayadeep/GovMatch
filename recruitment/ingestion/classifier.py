import re


def classify_document_type(title: str, url: str = "") -> str:
    """Classify recruitment documents based on title and URL patterns (Finding D8)."""
    text = f"{title} {url}".lower()

    # An age cut-off correction is a change to terms, even when the URL mentions results.
    if re.search(
        r"\b(corrigend(?:um|a)|addend(?:um|a)|amendments?|extension|errat[au]m?|"
        r"revised\s+dates?|cancellation|withdrawal|withdrawn)\b", text.replace("_", " ")
    ):
        return "corrigendum"

    # Results & scorecards
    if re.search(
        r"\b(results?|marks?|cut[\s-]?off(?!\s+(?:date|for age))|score[\s-]?card|merit[\s-]?list|selected\s+candidates|answer\s+key)\b",
        text,
    ):
        if re.search(r"\b(?:recruitment|notification|vacanc(?:y|ies)|applications?|advertisement|posts?)\b",
                     title.replace("_", " "), re.I) or re.search(r"\bmarks\s+(?:and|&)\s+spencer\b", title, re.I):
            return "unsure"
        return "result"

    # Admit cards & call letters
    if re.search(r"\b(admit[\s-]?card|hall[\s-]?ticket|call[\s-]?letter|e[\s-]?admit)\b", text):
        return "admit_card"

    # Standard recruitment notification
    return "notification"


def supporting_kind(pages):
    """Detect common non-standalone editions from the actual PDF, not its filename."""
    raw = " ".join(pages[0].split())
    head = " ".join(raw.encode("ascii", "ignore").decode().split())
    if re.search(r"\b(?:frequently asked questions|FAQs?)\b", head[:180], re.I):
        return "faq"
    if len(pages) <= 5 and re.search(
        r"\b(?:cancellation notice|corrigendum|addendum|errata|withdrawal notice)\b", head[:550], re.I
    ):
        return "corrigendum"
    if re.match(r"^(?:tentative|final|updated)\s+vacanc(?:y|ies)\s+(?:for|of)", head, re.I):
        return "vacancy_table"
    if re.match(r"^(?:S\.?\s*No\.?|Region State)\s", head, re.I) and re.search(
        r"\b(?:UR|SC|ST|EWS|OBC)(?:\s+(?:UR|SC|ST|EWS|OBC)){3,}\s+total\b", head[:300], re.I
    ):
        return "vacancy_table"
    if "GAZETTE" in raw.upper() or "REGD. NO." in head.upper():
        text = " ".join(" ".join(pages).split())
        if (re.search(r"MINISTRY OF RAILWAYS (?:\(RAILWAY BOARD\) )?NOTIFICATION", text, re.I)
                and re.search(r"recruitment rules", text, re.I)
                and not re.search(r"centralised employment notice|online applications are invited", text, re.I)):
            return "service_rules"
    return None
