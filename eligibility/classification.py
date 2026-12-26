"""Presentation-only legacy dashboard classifications; never eligibility rules."""


def classify_education(post):
    """Classify post into 10th Pass, 12th Pass, Undergraduate (UG), or Postgraduate (PG)."""
    text = f"{post.required_degree or ''} {post.qualification_text or ''}".lower()
    if any(
        (
            k in text
            for k in (
                "post graduate",
                "postgraduate",
                "master",
                "m.tech",
                "mtech",
                "m.sc",
                "msc",
                "mca",
                "me",
                "ph.d",
                "m.com",
            )
        )
    ):
        return "Postgraduate (PG)"
    if any((k in text for k in ("10th", "matric", "secondary school", "sslc"))):
        return "10th Pass"
    if any(
        (
            k in text
            for k in ("12th", "10+2", "higher secondary", "intermediate", "senior secondary")
        )
    ):
        return "12th Pass"
    return "Undergraduate (UG)"


def classify_sector(source_name, notification_title):
    """Classify post into sector: Railways, Banking, SSC, State PSC, UPSC, etc."""
    s_upper = (source_name or "").upper()
    title_lower = (notification_title or "").lower()
    if (
        "RRB" in s_upper
        or "RAILWAY" in s_upper
        or "railway" in title_lower
        or ("rrc" in title_lower)
    ):
        return "Railways"
    if "IBPS" in s_upper or "BANK" in s_upper or "SBI" in s_upper or ("bank" in title_lower):
        return "Banking & Finance"
    if "SSC" in s_upper or "cgl" in title_lower or "chsl" in title_lower or ("mts" in title_lower):
        return "Staff Selection (SSC)"
    if "TNPSC" in s_upper or "PSC" in s_upper or "state" in title_lower:
        return "State PSC"
    if "UPSC" in s_upper or "civil service" in title_lower:
        return "Civil Services (UPSC)"
    return "Other Commissions"


def classify_job_type(post):
    """Classify post into: Officer / Executive, Clerk / Assistant, Technical / Specialist, or General / Other."""
    text = f"{post.post_name or ''} {post.description or ''} {post.salary or ''}".lower()
    if any(
        (
            k in text
            for k in (
                "engineer",
                "technical",
                "technician",
                "it officer",
                "i.t.",
                "specialist",
                "medical",
                "research officer",
                "data analytics",
            )
        )
    ):
        return "Technical / Specialist"
    if any(
        (
            k in text
            for k in (
                "clerk",
                "typist",
                "assistant",
                "mts",
                "multi-tasking",
                "office assistant",
                "csa",
                "associate",
                "pointsman",
                "commercial cum ticket",
            )
        )
    ):
        return "Clerk / Assistant"
    if any(
        (
            k in text
            for k in (
                "officer",
                "manager",
                "inspector",
                "station master",
                "superintendent",
                "director",
                "scale-i",
                "scale-ii",
                "scale-iii",
                "executive",
                "jso",
            )
        )
    ):
        return "Officer / Executive"
    return "General / Other"


def classify_location(post):
    """Normalize state restriction to clean readable location."""
    raw = (post.state_restriction or "").strip()
    if not raw or raw.lower() in ("all india", "pan india", "any", "none"):
        return "All India"
    if "andhra" in raw.lower():
        return "Andhra Pradesh"
    if "tamil" in raw.lower():
        return "Tamil Nadu"
    if "delhi" in raw.lower():
        return "Delhi"
    return raw.title()
