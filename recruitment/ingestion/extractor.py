"""Rule-Based Extraction engine for Indian Government Recruitment Notifications.

Replaces the paid LLM (Anthropic Claude) extractor with a comprehensive,
zero-cost, offline regex + heuristic parser.  Indian government recruitment
notifications follow highly standardised formats, making rule-based
extraction both feasible and reliable.

Design:
    1. Title detection — scans for known post-title keywords.
    2. Vacancy extraction — looks for numeric vacancy counts near post titles.
    3. Age extraction — captures min/max age limits with common phrasings.
    4. Education extraction — degree / qualification level detection.
    5. Branch extraction — engineering / arts / science streams.
    6. Percentage extraction — minimum marks / CGPA requirements.
    7. Gender & state restrictions — parses restriction clauses.
    8. Experience extraction — parses experience requirements.
    9. Salary extraction — pay scale / CTC / pay level patterns.

All patterns are compiled once at module load for performance.
"""

from datetime import date
import hashlib
import logging
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ── In-memory extraction cache keyed by sha256(raw_text) ──────────────
_EXTRACTION_CACHE: dict[str, list[dict[str, Any]]] = {}


# ── Schema ────────────────────────────────────────────────────────────
class ExtractedPost(BaseModel):
    """Schema for structured recruitment post criteria extracted from notification text."""

    post_name: str = Field(..., description="Official title of the post")
    vacancies: Optional[int] = Field(None, description="Number of vacancies")
    age_min: Optional[int] = Field(None, description="Minimum age limit in years")
    age_max: Optional[int] = Field(
        None, description="Maximum age limit in years before relaxations"
    )
    required_degree: Optional[str] = Field(
        None,
        description="Primary qualification or degree required (e.g. Bachelor's Degree, B.E./B.Tech, 12th Standard)",
    )
    required_branch: Optional[str] = Field(
        None,
        description="Specific stream/branch if any (e.g. Computer Science, Mechanical) or None if open to any",
    )
    min_percentage: Optional[float] = Field(
        None, description="Minimum marks percentage required if specified"
    )
    gender_restriction: Optional[str] = Field(
        None, description="Gender eligibility if restricted (e.g. Female Only, Male Only) or None"
    )
    state_restriction: Optional[str] = Field(
        None, description="State domicile requirement if any or None"
    )
    experience: Optional[str] = Field(
        None, description="Experience requirement string or None/No experience"
    )
    salary: Optional[str] = Field(None, description="Pay scale, level, or approximate monthly pay")
    qualification_text: Optional[str] = Field(
        None, description="Exact educational qualification clause summary"
    )
    quoted_clause: str = Field(
        ...,
        description="Verbatim quote from the text stating age, qualification, and key eligibility",
    )
    confidence: Literal["high", "medium", "low"] = Field(
        "high", description="Extraction confidence level"
    )
    needs_review: bool = Field(False, description="Whether the post requires administrative review")


# ── Pre-compiled regex patterns ───────────────────────────────────────

# Post title keywords (case-insensitive)
_POST_TITLE_KEYWORDS = (
    "officer",
    "assistant",
    "clerk",
    "inspector",
    "engineer",
    "constable",
    "manager",
    "sub-inspector",
    "sub inspector",
    "technician",
    "stenographer",
    "havildar",
    "junior",
    "senior",
    "director",
    "accountant",
    "auditor",
    "secretary",
    "analyst",
    "programmer",
    "scientist",
    "examiner",
    "superintendent",
    "advisor",
    "specialist",
    "consultant",
    "translator",
    "teacher",
    "lecturer",
    "professor",
    "librarian",
    "nurse",
    "pharmacist",
    "attendant",
    "peon",
    "loco pilot",
    "guard",
    "gangman",
    "trackman",
    "goods guard",
    "station master",
    "pointsman",
    "ticket collector",
    "commercial cum ticket clerk",
    "ministerial",
    "group a",
    "group b",
    "group c",
    "group d",
    "level 1",
    "level 2",
    "level 3",
    "level 4",
    "level 5",
    "level 6",
    "grade",
    "post",
    "designation",
)

# Comprehensive age patterns (Finding D2)
_AGE_RANGE_PATTERNS = [
    re.compile(r"\bminimum\s+(\d{2})\s*years?\s*(?:and|,|&)\s*maximum\s+(\d{2})\s*years?\b", re.I),
    re.compile(r"(?:आयु|उम्र)(?:\s*सीमा)?\s*[:–-]?\s*(\d{2})\s*(?:वर्ष)?\s*(?:से|–|-)\s*(\d{2})\s*वर्ष"),
    re.compile(r"न्यूनतम\s*(?:आयु)?\s*[:–-]?\s*(\d{2})\s*वर्ष\s*(?:और|एवं|,)?\s*"
               r"अधिकतम\s*(?:आयु)?\s*[:–-]?\s*(\d{2})\s*वर्ष"),
    re.compile(
        r"\b(?:between|from)\s*(\d{2})\s*(?:years?)?\s*(?:to|and|-|–)\s*(\d{2})\s*(?:years?)?\b",
        re.I,
    ),
    re.compile(r"age\s*(?:limit)?\s*[:\-–]?\s*(\d{2})\s*(?:to|-|–)\s*(\d{2})\s*(?:years?)?", re.I),
]

_AGE_MAX_PATTERNS = [
    re.compile(r"\bnot\s+above\s+(\d{2})\s*years?\b", re.I),
    re.compile(r"(?:maximum|max|upper)\s*age\s*(?:limit)?\s*[:\-–]?\s*(\d{2})\s*(?:years?)?", re.I),
    re.compile(
        r"age\s*(?:limit|criteria)?\s*[:\-–]?\s*(?:not\s+(?:exceeding|more\s+than))\s*(\d{2})", re.I
    ),
    re.compile(
        r"(?:should\s+(?:not\s+)?(?:have|be)\s+(?:more|above|exceed))\s*(?:than)?\s*(\d{2})\s*(?:years?)?",
        re.I,
    ),
    re.compile(r"(?:between|from)\s+\d{2}\s*(?:to|and|-|–)\s*(\d{2})\s*(?:years?)?", re.I),
    re.compile(r"age\s*(?:limit)?\s*[:\-–]?\s*\d{2}\s*(?:to|-|–)\s*(\d{2})\s*(?:years?)?", re.I),
    re.compile(r"(\d{2})\s*years?\s*(?:as on|as of)", re.I),
    re.compile(r"age\s*(?:limit)?\s*[:\-–]?\s*(\d{2})\s*(?:years?)?(?!\s*(?:to|-|–|\d))", re.I),
]

_AGE_MIN_PATTERNS = [
    re.compile(r"(?:minimum|min|lower)\s*age\s*(?:limit)?\s*[:\-–]?\s*(\d{2})\s*(?:years?)?", re.I),
    re.compile(r"(?:between|from)\s+(\d{2})\s*(?:to|and|-|–)\s*\d{2}", re.I),
    re.compile(r"age\s*(?:limit)?\s*[:\-–]?\s*(\d{2})\s*(?:to|-|–)\s*\d{2}\s*(?:years?)?", re.I),
    re.compile(r"not\s+(?:less|below|under)\s+(?:than\s+)?(\d{2})\s*(?:years?)?", re.I),
]

# Vacancy patterns
_VACANCY_PATTERNS = [
    re.compile(
        r"\b(?:vacanc(?:ies|y)|(?:no\.?|number|total)\s+(?:of\s+)?(?:posts?|positions?)|posts|positions)"
        r"\s*[:\-–]?\s*(\d(?:[\d,]*\d)?)\b(?!\s*[/.-]\d)",
        re.I,
    ),
    re.compile(r"(?<![\w/])(\d[\d,]*)\s*(?:vacanc(?:ies|y)|posts?|positions?)\b", re.I),
]

# Degree / qualification patterns (Finding D3: context required for short acronyms like B.E., M.E., B.A.)
_DEGREE_PATTERNS = [
    # Engineering degrees
    (
        re.compile(
            r"(?:\b(?:degree\s+(?:in|of)\s+|qualification\s*[:\-–]?\s*|possess(?:ing)?\s+|passed\s+|graduate\s+in\s+)(?:B\.?E\.?|B\.?Tech\.?)|(?<!\w)B\.E\.(?!\w)|(?<!\w)B\.Tech(?!\w)|Bachelor\s+of\s+(?:Engineering|Technology))\b",
            re.I,
        ),
        "B.E./B.Tech",
    ),
    (
        re.compile(
            r"(?:\b(?:degree\s+(?:in|of)\s+|qualification\s*[:\-–]?\s*|possess(?:ing)?\s+|passed\s+|post[\s-]?graduate\s+in\s+)(?:M\.?E\.?|M\.?Tech\.?)|(?<!\w)M\.E\.(?!\w)|(?<!\w)M\.Tech(?!\w)|Master\s+of\s+(?:Engineering|Technology))\b",
            re.I,
        ),
        "M.E./M.Tech",
    ),
    # Science degrees
    (re.compile(r"\b(?:B\.?Sc\.?|Bachelor\s+of\s+Science)\b", re.I), "B.Sc."),
    (re.compile(r"\b(?:M\.?Sc\.?|Master\s+of\s+Science)\b", re.I), "M.Sc."),
    # Commerce
    (re.compile(r"\b(?:B\.?Com\.?|Bachelor\s+of\s+Commerce)\b", re.I), "B.Com"),
    (re.compile(r"\b(?:M\.?Com\.?|Master\s+of\s+Commerce)\b", re.I), "M.Com"),
    # Arts
    (
        re.compile(
            r"(?:\b(?:degree\s+(?:in|of)\s+|qualification\s*[:\-–]?\s*|possess(?:ing)?\s+|passed\s+|graduate\s+in\s+)(?:B\.?A\.?)|(?<!\w)B\.A\.(?!\w)|Bachelor\s+of\s+Arts)\b",
            re.I,
        ),
        "B.A.",
    ),
    (
        re.compile(
            r"(?:\b(?:degree\s+(?:in|of)\s+|qualification\s*[:\-–]?\s*|possess(?:ing)?\s+|passed\s+|post[\s-]?graduate\s+in\s+)(?:M\.?A\.?)|(?<!\w)M\.A\.(?!\w)|Master\s+of\s+Arts)\b",
            re.I,
        ),
        "M.A.",
    ),
    # Computer Applications
    (re.compile(r"\b(?:B\.?C\.?A\.?|Bachelor\s+of\s+Computer\s+Applications?)\b", re.I), "BCA"),
    (re.compile(r"\b(?:M\.?C\.?A\.?|Master\s+of\s+Computer\s+Applications?)\b", re.I), "MCA"),
    # MBA
    (re.compile(r"\b(?:M\.?B\.?A\.?|Master\s+of\s+Business\s+Administration)\b", re.I), "MBA"),
    # Medical / Pharmacy
    (re.compile(r"\b(?:M\.?B\.?B\.?S\.?)\b", re.I), "MBBS"),
    (re.compile(r"\b(?:B\.?Pharm\.?|Bachelor\s+of\s+Pharmacy)\b", re.I), "B.Pharm"),
    # Law
    (re.compile(r"\b(?:LL\.?B\.?|Bachelor\s+of\s+Laws?)\b", re.I), "LL.B"),
    # Generic degree / graduation
    (re.compile(r"\bpost[\s-]?graduat(?:e|ion)\b", re.I), "Post-Graduate Degree"),
    (
        re.compile(
            r"\b(?:graduat(?:e|ion)|bachelor'?s?\s*degree|degree\s+from\s+(?:a\s+)?recogni[sz]ed\s+university)\b",
            re.I,
        ),
        "Bachelor's Degree",
    ),
    # Diploma
    (re.compile(r"\b(?:diploma\s+in\s+\w[\w\s]{2,30}|diploma)\b", re.I), "Diploma"),
    # 12th / Higher Secondary
    (
        re.compile(
            r"\b(?:12th|(?:higher|senior)\s+secondary|10\+2|intermediate|plus\s+two|HSC)\b", re.I
        ),
        "12th Standard",
    ),
    # 10th / Matriculation
    (
        re.compile(
            r"\b(?:10th|(?:secondary|high)\s+school|matriculat(?:e|ion)|SSLC|SSC(?!\s*(?:CGL|CHSL|MTS|GD|JE|JHT|CPO|steno)))\b",
            re.I,
        ),
        "10th Standard",
    ),
    # ITI
    (re.compile(r"\bITI\b", re.I), "ITI Certificate"),
]

# Branch / stream patterns
_BRANCH_PATTERNS = [
    re.compile(
        r"(?:branch|stream|discipline|specializ?ation)\s*[:\-–]?\s*([\w\s/,&]+?)(?:\.|$|\n)", re.I
    ),
    re.compile(
        r"(?:in\s+)?(Computer\s+Science|Mechanical|Electrical|Electronics|Civil|Chemical|Information\s+Technology|IT|ECE|EEE|CSE)\b",
        re.I,
    ),
]

# Percentage / CGPA patterns
_PERCENTAGE_PATTERNS = [
    re.compile(r"(\d{2}(?:\.\d+)?)\s*%\s*(?:marks?|aggregate|minimum)?", re.I),
    re.compile(r"(?:minimum|min|at\s+least)\s*(?:marks?\s+)?(?:of\s+)?(\d{2}(?:\.\d+)?)\s*%", re.I),
    re.compile(r"(?:marks?|aggregate)\s*[:\-–]?\s*(\d{2}(?:\.\d+)?)\s*%", re.I),
]

# Salary / Pay patterns
_SALARY_PATTERNS = [
    re.compile(
        r"(?:pay\s+(?:scale|band|level|matrix))\s*[:\-–]?\s*([\w\s,\-–/\.₹Rs]+?)(?:\.|$|\n)", re.I
    ),
    re.compile(r"(?:level|grade\s+pay)\s*[:\-–]?\s*([\d,\-–]+)", re.I),
    re.compile(r"(?:₹|Rs\.?\s*)([\d,]+)\s*(?:/-|per\s+month|p\.?m\.?)?", re.I),
    re.compile(
        r"(?:CTC|salary|remuneration|emoluments?)\s*[:\-–]?\s*([\w\s,\-–/\.₹Rs]+?)(?:\.|$|\n)", re.I
    ),
]

# Gender restriction patterns
_GENDER_PATTERNS = [
    re.compile(r"\b((?:male|men)\s+only)\b", re.I),
    re.compile(r"\b((?:female|women)\s+only)\b", re.I),
    re.compile(r"\bonly\s+(male|female|men|women)\b", re.I),
    re.compile(r"\b((?:both|male\s*(?:and|&|/)\s*female|men\s*(?:and|&|/)\s*women))\b", re.I),
]

# Experience patterns
_EXPERIENCE_PATTERNS = [
    re.compile(r"(\d+)\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp\.?)", re.I),
    re.compile(r"(?:experience|exp\.?)\s*[:\-–]?\s*(\d+)\s*(?:years?|yrs?)", re.I),
    re.compile(
        r"\b(no\s+(?:experience|exp\.?)\s*(?:required)?|fresher|nil\s+experience|not\s+required)\b",
        re.I,
    ),
]

# State / domicile patterns
_STATE_PATTERNS = [
    re.compile(
        r"(?:domicile|resident|state)\s*(?:of|from|:)?\s*(Tamil\s*Nadu|Karnataka|Andhra\s*Pradesh|Telangana|Kerala|Maharashtra|Uttar\s*Pradesh|Madhya\s*Pradesh|Rajasthan|Gujarat|Bihar|West\s*Bengal|Odisha|Punjab|Haryana|Uttarakhand|Jharkhand|Chhattisgarh|Assam|Goa|Himachal\s*Pradesh|J&?K|Jammu\s*(?:&|and)\s*Kashmir|Delhi|NCT)",
        re.I,
    ),
]


# ── Helpers ───────────────────────────────────────────────────────────


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _first_match(patterns: list[re.Pattern], text: str) -> Optional[re.Match]:
    """Return the first match from a list of compiled regex patterns."""
    for pat in patterns:
        m = pat.search(text)
        if m:
            return m
    return None


def _extract_vacancy(text: str) -> Optional[int]:
    """Extract total vacancy count from text."""
    m = _first_match(_VACANCY_PATTERNS, text)
    if m:
        try:
            value = int(m.group(1).replace(",", ""))
            return value if value <= 2147483647 else None
        except (ValueError, IndexError):
            pass
    return None


def _extract_age_range(text: str) -> tuple[Optional[int], Optional[int]]:
    """Extract age min and max from range patterns (Finding D2)."""
    m = _first_match(_AGE_RANGE_PATTERNS, text)
    if m:
        try:
            min_val = int(m.group(1))
            max_val = int(m.group(2))
            if 15 <= min_val <= 45 and 18 <= max_val <= 65:
                return min_val, max_val
        except (ValueError, IndexError):
            pass
    return None, None


def _extract_age_cutoff_date(text: str) -> Optional[date]:
    """Extract cut-off date from context (e.g. 'Age as on 01.08.2026' or 'Age (as on 01/08/2026)') (Finding D2)."""
    m = re.search(
        r"age\s*(?:\(as\s+on\s+|as\s+on\s+|as\s+at\s+)(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})",
        text,
        re.I,
    )
    if m:
        try:
            from datetime import date

            day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if year < 100:
                year += 2000
            return date(year, month, day)
        except Exception:
            pass
    return None


def _extract_age_max(text: str) -> Optional[int]:
    """Extract maximum age limit."""
    range_min, range_max = _extract_age_range(text)
    if range_max:
        return range_max

    m = _first_match(_AGE_MAX_PATTERNS, text)
    if m:
        try:
            val = int(m.group(1))
            if 18 <= val <= 65:
                return val
        except (ValueError, IndexError):
            pass
    return None


def _extract_age_min(text: str) -> Optional[int]:
    """Extract minimum age limit."""
    range_min, range_max = _extract_age_range(text)
    if range_min:
        return range_min

    m = _first_match(_AGE_MIN_PATTERNS, text)
    if m:
        try:
            val = int(m.group(1))
            if 15 <= val <= 40:
                return val
        except (ValueError, IndexError):
            pass
    return None


def _essential(text):
    return "\n".join(part for part in re.split(r"[;\n]", text)
                     if not re.search(r"\b(?:desirable|preferred|preferable)\b", part, re.I))


def _extract_degree(text: str) -> Optional[str]:
    """Extract the highest matching degree from text."""
    text = _essential(text)
    for pat, degree_name in _DEGREE_PATTERNS:
        if pat.search(text):
            return degree_name
    return None


def _extract_branch(text: str) -> Optional[str]:
    """Extract branch / stream requirement."""
    for pat in _BRANCH_PATTERNS:
        m = pat.search(text)
        if m:
            branch = m.group(1).strip().rstrip(",. ")
            if len(branch) > 2 and len(branch) < 80:
                return branch
    return None


_RELAXED_MARKS = re.compile(
    r"(?<![\d.])(\d{2,3}(?:\.\d+)?)\s*%\s*marks?\s*\(\s*(\d{2,3}(?:\.\d+)?)\s*%"
    r"\s*(?:marks?\s*)?for\s+(SC\s*/\s*ST|SC|ST|OBC|EWS)\s*\)", re.I)


def _extract_percentage(text: str) -> Optional[float]:
    """Extract minimum percentage requirement, strictly excluding reservation/disability percentages (Finding D5)."""
    relaxed = _RELAXED_MARKS.search(text)
    if relaxed and 0 < float(relaxed[2]) < float(relaxed[1]) <= 100:
        return float(relaxed[1])
    lines = text.splitlines()
    for line in lines:
        line_clean = line.strip()
        if not line_clean:
            continue
        # Strictly skip lines indicating reservation quota or benchmark disability percentages
        if re.search(
            r"\b(disabilit(?:y|ies)|pwd|benchmark|reservation|quota|relax(?:ation)?|obc|sc|st|ews|category)\b",
            line_clean,
            re.I,
        ):
            continue

        m = _first_match(_PERCENTAGE_PATTERNS, line_clean)
        if m:
            try:
                val = float(m.group(1))
                if 30 <= val <= 100:
                    return val
            except (ValueError, IndexError):
                pass
    return None


def _extract_gender(text: str) -> Optional[str]:
    """Extract gender restriction."""
    for pat in _GENDER_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1).strip().title()
    return None


def _extract_experience(text: str) -> Optional[str]:
    """Extract experience requirement."""
    for pat in _EXPERIENCE_PATTERNS:
        m = pat.search(text)
        if m:
            raw = m.group(0).strip()
            return raw
    return None


def _extract_state(text: str) -> Optional[str]:
    """Extract state domicile restriction."""
    for pat in _STATE_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1).strip()
    return None


def _extract_salary(text: str) -> Optional[str]:
    """Extract salary / pay scale information."""
    m = _first_match(_SALARY_PATTERNS, text)
    if m:
        salary = m.group(0).strip()[:100]
        return salary
    return None


def _find_eligibility_clause(lines: list[str], text: str) -> str:
    """Find the best eligibility-related quote from the document."""
    eligibility_keywords = (
        "eligib",
        "qualif",
        "educational",
        "age limit",
        "essential",
        "requirement",
    )
    for line in lines:
        low = line.lower()
        if any(kw in low for kw in eligibility_keywords) and len(line) > 30:
            return line[:300]
    # Fallback: return first substantial line
    for line in lines:
        if len(line) > 40:
            return line[:300]
    return text[:200]


def _detect_post_titles(text: str, lines: list[str]) -> list[str]:
    """Detect post/designation titles from the notification text.

    Strategy:
    1. Look for lines containing known post-title keywords.
    2. Look for tabular patterns like "Sr. No." or "Post Name" followed by titles.
    3. Deduplicate and return up to 5 titles.
    """
    lines = [line for line in lines if not re.search(
        r"\b(?:how to apply|advertisement for post|apply for the post)\b", line, re.I)]
    titles: list[str] = []
    seen: set[str] = set()

    # Strategy 1: Lines with post keywords
    for line in lines[:100]:  # First 100 lines usually contain post details
        low = line.lower()
        # Skip very long lines (usually paragraphs, not titles)
        if len(line) > 100:
            continue
        # Skip lines that are just section headers
        if low.strip() in ("post", "posts", "designation", "name of post", "name of the post"):
            continue

        for kw in _POST_TITLE_KEYWORDS:
            if kw in low:
                # Clean up the title
                title = line.strip().rstrip(".:;,")
                # Remove common prefixes like serial numbers
                title = re.sub(r"^[\d\.\)\-]+\s*", "", title).strip()
                if title and len(title) > 3 and title.lower() not in seen:
                    titles.append(title)
                    seen.add(title.lower())
                break

    # Strategy 2: Look for "Name of Post" / "Post Name" table headers
    post_header_pat = re.compile(
        r"(?:name\s+of\s+(?:the\s+)?post|post\s+name|designation)\s*[:\-–]?\s*(.+)",
        re.I,
    )
    for line in lines[:80]:
        m = post_header_pat.match(line.strip())
        if m:
            candidate = m.group(1).strip().rstrip(".:;,")
            candidate = re.sub(r"^[\d\.\)\-]+\s*", "", candidate).strip()
            if candidate and len(candidate) > 3 and candidate.lower() not in seen:
                titles.append(candidate)
                seen.add(candidate.lower())

    # If nothing found, try to extract from the first few lines
    if not titles:
        for line in lines[:10]:
            if len(line.strip()) > 10 and len(line.strip()) < 80:
                titles.append(line.strip())
                break

    # Finding D4: Remove arbitrary cap of 5 posts to handle full notification lists
    return titles


# ── Main extraction functions ─────────────────────────────────────────


def extract_posts_fallback(raw_text: str) -> list[ExtractedPost]:
    """Enhanced rule-based extraction for Indian government recruitment notifications.

    This is the primary extraction engine (no API required).
    Handles SSC, RRB, IBPS, UPSC, TNPSC, and other standard formats.
    """
    posts: list[ExtractedPost] = []
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    # Detect post titles
    titles = _detect_post_titles(raw_text, lines)

    # Extract common fields (often shared across posts in a notification)
    global_age_max = _extract_age_max(raw_text)
    global_age_min = _extract_age_min(raw_text)
    global_vacancy = _extract_vacancy(raw_text)
    global_degree = _extract_degree(raw_text)
    global_branch = _extract_branch(raw_text)
    global_percentage = _extract_percentage(raw_text)
    global_gender = _extract_gender(raw_text)
    global_experience = _extract_experience(raw_text)
    global_state = _extract_state(raw_text)
    global_salary = _extract_salary(raw_text)
    global_clause = _find_eligibility_clause(lines, raw_text)

    for title in titles:
        # Try to find title-specific section in the text for localised extraction
        title_lower = title.lower()
        section_text = ""
        for i, line in enumerate(lines):
            if title_lower in line.lower():
                # Grab surrounding context (up to 20 lines after the title)
                section_lines = lines[i : i + 20]
                section_text = "\n".join(section_lines)
                break

        # Local extraction (override globals if title-specific data exists)
        local_age_max = _extract_age_max(section_text) if section_text else None
        local_age_min = _extract_age_min(section_text) if section_text else None
        local_degree = _extract_degree(section_text) if section_text else None
        local_branch = _extract_branch(section_text) if section_text else None
        local_percentage = _extract_percentage(section_text) if section_text else None
        local_vacancy = _extract_vacancy(section_text) if section_text else None
        local_salary = _extract_salary(section_text) if section_text else None
        local_clause = (
            _find_eligibility_clause(section_text.splitlines(), section_text)
            if section_text
            else None
        )

        # Merge: local overrides global
        age_max = local_age_max or global_age_max
        age_min = local_age_min or global_age_min
        degree = local_degree or global_degree
        branch = local_branch or global_branch
        percentage = local_percentage or global_percentage
        vacancy = local_vacancy or global_vacancy
        salary = local_salary or global_salary
        clause = local_clause or global_clause

        # Determine confidence
        matched_fields = sum(
            1
            for v in [degree, branch, percentage, global_gender, global_experience]
            if v is not None
        )
        if matched_fields >= 3:
            confidence: Literal["high", "medium", "low"] = "high"
        elif matched_fields >= 1:
            confidence = "medium"
        else:
            confidence = "low"

        # Finding D2: Reject invalid age range (min >= max) and flag for review
        needs_review = False
        if age_min is not None and age_max is not None and age_min >= age_max:
            age_min = None
            age_max = None
            needs_review = True
            confidence = "low"

        posts.append(
            ExtractedPost(
                post_name=title,
                vacancies=vacancy,
                age_min=age_min,
                age_max=age_max,
                required_degree=degree,
                required_branch=branch,
                min_percentage=percentage,
                gender_restriction=global_gender,
                state_restriction=global_state,
                experience=global_experience,
                salary=salary or None,
                qualification_text=degree,
                quoted_clause=clause,
                confidence=confidence,
                needs_review=needs_review,
            )
        )

    return posts


def extract_posts(raw_text: str, api_key: Optional[str] = None) -> list[ExtractedPost]:
    """Extract recruitment posts from notification text.

    Uses the enhanced rule-based extractor (zero cost, no API key required).
    The ``api_key`` parameter is retained for backward compatibility but is
    no longer used — the deterministic engine handles all extraction.
    """
    if not raw_text.strip():
        return []

    cache_key = _hash_text(raw_text)
    if cache_key in _EXTRACTION_CACHE:
        cached_data = _EXTRACTION_CACHE[cache_key]
        return [(ReviewDraft if "pathways" in item else ExtractedPost)(**item) for item in cached_data]

    logger.info("Extracting posts using enhanced rule-based engine (zero-cost, offline).")
    if _ROLE.search(raw_text) and (_RELAXED_MARKS.search(raw_text) or re.search(r"\bor\b", raw_text, re.I)):
        results = extract_scoped_posts(raw_text)
    else:
        results = extract_posts_fallback(raw_text)
        if len(results) == 1:
            results = [_with_routes(results[0], raw_text)]
    if len(_EXTRACTION_CACHE) >= 128:
        _EXTRACTION_CACHE.pop(next(iter(_EXTRACTION_CACHE)))
    _EXTRACTION_CACHE[cache_key] = [p.model_dump() for p in results]
    return results


_ROLE = re.compile(
    r"^[ \t]*(?:\d+[.)]\s*)?(?:name of (?:the )?post|post(?: name)?|designation)"
    r"\s*[:–-]\s*(?P<title>[^\r\n\f]{2,150})$", re.I | re.M,
)
_CUTOFF = re.compile(
    r"\bage\s*(?:limit\s*)?\(?\s*as\s+(?:on|at)\s+"
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4})\b",
    re.I,
)


def scoped_cutoff(text):
    """Only assign a notice-level date when all explicit age dates agree."""
    from datetime import datetime

    dates = set()
    for match in _CUTOFF.finditer(text):
        value = " ".join(match[1].split())
        for pattern in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y"):
            try:
                dates.add(datetime.strptime(value, pattern).date())
                break
            except ValueError:
                continue
        else:
            return None
    return dates.pop() if len(dates) == 1 else None


class ReviewDraft(ExtractedPost):
    pathways: dict = Field(default_factory=dict)


def _with_routes(post, body):
    essential = _essential(body)
    degrees = []
    if re.search(r"\bor\b", essential, re.I):
        degrees = list(dict.fromkeys(d for part in re.split(r"\bor\b", essential, flags=re.I)
                                     if (d := _extract_degree(part))))
    marks = _RELAXED_MARKS.search(essential)
    if marks and not 0 < float(marks[2]) < float(marks[1]) <= 100:
        marks = None
    if not marks and len(degrees) < 2:
        return post
    values = post.model_dump()
    common = "Verify the complete qualification and applicable concessions."
    if marks:
        common = f"General marks {marks[1]}%. {marks[3]} marks {marks[2]}%. Verify category evidence."
    if len(degrees) > 1:
        values.update(required_degree=None, required_branch=None,
                      qualification_text=" OR ".join(degrees)[:500])
    routes = [{"label": d, "degrees": [d]} for d in (degrees or [post.required_degree]) if d]
    values.update(needs_review=True, confidence="low", pathways={
        "reference": "Extracted alternatives. Review the original clause before applying.",
        "common": common, "limits": {}, "routes": routes or [{"label": "Verify qualification"}],
    })
    if marks:
        categories = re.split(r"\s*/\s*", marks[3].lower())
        values["pathways"]["marks"] = {"general": float(marks[1]),
                                       **{c: float(marks[2]) for c in categories}}
    return ReviewDraft(**values)


def table_drafts(rows):
    """Only bind cells when a complete row has explicit, unambiguous headers."""
    labels = {"post": "name", "post name": "name", "name of post": "name", "name of the post": "name",
              "designation": "name", "age": "age", "age limit": "age", "vacancies": "seats",
              "no. of posts": "seats", "qualification": "degree", "educational qualification": "degree"}
    header = None
    for row in rows:
        if not all(isinstance(cell, str) for cell in row):
            continue
        cells = [" ".join(cell.split()) for cell in row]
        keys = [labels.get(cell.lower()) for cell in cells]
        if "name" in keys:
            known = [key for key in keys if key]
            header = keys if len(set(known)) == len(known) >= 3 else None
            continue
        if not header or len(header) != len(cells):
            continue
        data = dict(zip(header, cells))
        title = data["name"]
        if not 2 <= len(title) <= 150 or title.lower() in ("total", "grand total"):
            continue
        body = f"Age: {data.get('age', '')}\nQualification: {data.get('degree', '')}"
        seats = data.get("seats", "")
        vacancy = int(seats) if re.fullmatch(r"\d{1,7}", seats) else None
        low, high = _extract_age_range(body)
        if low is not None and low >= high:
            low = high = None
        degree = _extract_degree(data.get("degree", ""))
        yield _with_routes(ExtractedPost(
            post_name=title, vacancies=vacancy, age_min=low, age_max=high, required_degree=degree,
            qualification_text=data.get("degree", "")[:500] or None, min_percentage=_extract_percentage(body),
            quoted_clause=" | ".join(cells), needs_review=True, confidence="low"), body)


def extract_scoped_posts(text, *, explicit_only=False):
    """Never copy document-wide criteria between distinct role leads."""
    if not text.strip():
        return []
    rows = [re.split(r"\s*\|\s*|\t+", line.strip().strip("|")) for line in text.splitlines()
            if "|" in line or "\t" in line]
    table = list(table_drafts(rows))
    if table:
        return table
    headings = list(_ROLE.finditer(text))
    if not headings:
        titles = _detect_post_titles(text, [s.strip() for s in text.splitlines() if s.strip()])
        if explicit_only and (len(titles) != 1 or not re.fullmatch(
                r"[\w .()/-]{2,85}\b(?:officer|engineer|assistant|inspector|technician|clerk|manager)",
                titles[0], re.I)):
            return []
        if len(titles) != 1:
            return [ExtractedPost(post_name=t, quoted_clause="", confidence="low", needs_review=True) for t in titles]
        return [p.model_copy(update={"needs_review": True}) for p in extract_posts(text)]

    roles = []
    for i, heading in enumerate(headings):
        end = headings[i+1].start() if i+1 < len(headings) else len(text)
        body = text[heading.end():end]
        body = re.split(r"(?im)^\s*(?:general instructions|common conditions|notes for all posts)\b", body)[0]
        low, high = _extract_age_min(body), _extract_age_max(body)
        if low is not None and high is not None and low >= high:
            low = high = None
        degree = _extract_degree(body)
        roles.append(_with_routes(ExtractedPost(
            post_name=heading["title"].strip(), vacancies=_extract_vacancy(body),
            age_min=low, age_max=high, required_degree=degree, qualification_text=degree,
            required_branch=_extract_branch(body), min_percentage=_extract_percentage(body),
            gender_restriction=_extract_gender(body), state_restriction=_extract_state(body),
            experience=_extract_experience(body), salary=_extract_salary(body),
            quoted_clause=text[heading.start():heading.end()+len(body)].strip(),
            needs_review=True, confidence="low",
        ), body))
    return roles


def _summary_facts(text, page):
    """Keep summary totals and qualified limits out of individual post rules."""
    def fact(field, value, match, scope):
        return dict(field=field, value=value, page=page, quote=match[0],
                    normalized_offset=match.start(), scope=scope)

    for match in re.finditer(
        r"\bfor a total of (\d{1,6})(?: CF| ?\((\d+)(?: Fresh)? \+ (\d+) (?:CF|Carry forwarded)\))?"
        r" vacancies in the scale of pay\b",
        text, re.I,
    ):
        total = int(match[1])
        if not match[2] or total == int(match[2]) + int(match[3]):
            yield fact("vacancy_total", total, match, "advertised total including carry forward")

    for match in re.finditer(
        r"\bAge \(as on (\d{2}\.\d{2}\.\d{4})\) Total Vacancies "
        r"(Various Posts in Level \d+ of \d+th CPC Pay Matrix) \d+ As per Annexure A "
        r"(\d{2})[-–](\d{2}) Years (\d{1,6}) Railway Zone-wise\b", text, re.I,
    ):
        low, high = int(match[3]), int(match[4])
        if 14 <= low < high <= 80:
            scope = f"{match[2]} as on {match[1]}"
            yield fact("age_range", dict(minimum=low, maximum=high, scope=scope), match, scope)
            yield fact("vacancy_total", int(match[5]), match, scope)

    for match in re.finditer(
        r"\bmust have attained the age of (\d{2}) years and must not have attained the age of "
        r"(\d{2}) years on the first day of the month of January of the year in which the "
        r"Examination is to be held \[i\.e\. as on 1st January,\s*(\d{4})\]", text, re.I,
    ):
        low, high = int(match[1]), int(match[2])
        if 14 <= low < high <= 80:
            scope = f"clause at {match.start()} on 1 January {match[3]}"
            yield fact("age_minimum", low, match, scope)
            yield fact("age_below", high, match, scope)
    for match in re.finditer(
        r"\bmust not have attained the age of (\d{2}) years as on "
        r"\d{1,2}(?:st|nd|rd|th)? [A-Za-z]+,? \d{4}\b", text, re.I,
    ):
        yield fact("age_below", int(match[1]), match, "general limit before exceptions")
    for match in re.finditer(
        r"\bHowever, for ([^.;:]{1,100}?) the upper age limit must not exceed (\d{2})\b", text, re.I,
    ):
        yield fact("age_exception_max", int(match[2]), match, re.sub(r" and$", "", match[1], flags=re.I))


def scoped_evidence(pages):
    """Locate explicit application deadlines and age clauses without flattening exceptions."""
    from datetime import datetime

    patterns = {
        "application_close": re.compile(
            r"(?:\blast date(?: and time)?(?: for (?:receipt of |submission of )?(?:online )?applications?"
            r"| to apply(?: online)?)?\s*[:–-]?\s*|"
            r"\bclosing date (?:for submission of online applications?|"
            r"& time (?:of|for) online (?:applications? submission|submission of applications?))\s*:?\s*|"
            r"(?:\bon-?line registration(?: including edit/modification)?(?: of application)? by (?:the )?candidates"
            r"|\bapply online through [^:]{0,50}https://psc\.ap\.gov\.in/?\.? "
            r"(?:the application can be submitted )?from)"
            r"\s+\d{1,2}[./-]\d{1,2}[./-]\d{4}(?:\s+to\s+|\s*[-–]\s*))"
            r"(?P<day>\d{1,2}[./-]\d{1,2}[./-]\d{4})\b", re.I),
        "application_open": re.compile(
            r"\bopening date & time of online registration of applications? "
            r"(?P<day>\d{1,2}[./-]\d{1,2}[./-]\d{4})\b", re.I),
        "notification_date": re.compile(
            r"\bdate of publication (?P<day>\d{1,2}[./-]\d{1,2}[./-]\d{4})"
            r"(?= opening date & time of online registration of applications?)|"
            r"\b(?:notification|ministry of railways \(railway board\)) "
            r"New Delhi,\s+the\s+(?P<date>\d{1,2}(?:st|nd|rd|th)? "
            r"[A-Za-z]+,\s*\d{4})\b", re.I),
        "age_range": re.compile(
            r"\b(?:age limit for (?P<scope>[^.;:]{1,100}?) is |"
            r"(?P<grade>Stenographer Grade ['‘]?[CD]['’]?): |"
            r"(?P<group>candidates within the age group) of |"
            r"(?P<dated>age \(as on \d{2}[./-]\d{2}[./-]\d{4}\)): Minimum: )"
            r"(?P<low>\d{2})\s*(?(dated)years Maximum:|(?:-|–|to))\s*"
            r"(?P<high>\d{2}) years\b", re.I),
    }
    result = []
    for page, raw in enumerate(pages, 1):
        text = " ".join(raw.split())
        result.extend(_summary_facts(text, page))
        for name, pattern in patterns.items():
            for match in pattern.finditer(text):
                if name == "notification_date" and match["date"]:
                    stamp = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", match["date"], flags=re.I)
                    try:
                        value = datetime.strptime(stamp.replace(",", " "), "%d %B %Y").date().isoformat()
                    except ValueError:
                        continue
                elif name in ("application_close", "application_open", "notification_date"):
                    try:
                        day = re.sub(r"[./]", "-", match["day"])
                        value = datetime.strptime(day, "%d-%m-%Y").date().isoformat()
                    except ValueError:
                        continue
                else:
                    low, high = int(match["low"]), int(match["high"])
                    if not 14 <= low < high <= 80:
                        continue
                    scope = match["scope"] or match["grade"] or match["group"] or match["dated"]
                    value = dict(minimum=low, maximum=high, scope=scope)
                result.append(dict(field=name, value=value, page=page,
                                   quote=match[0], normalized_offset=match.start()))
    return result
