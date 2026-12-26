"""Parse APCRDA contract tables only when their post boundaries can be reconciled."""

import re
from unicodedata import normalize

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post


def _clean(text):
    return " ".join(normalize("NFKC", text).split())


def _require(condition):
    if not condition:
        raise IngestionError("apcrda_structure_unverified")


def _post(notice, name, count, qualification, route, reference, **kwargs):
    post = Post(
        notification=notice, post_name=name, vacancies=count,
        qualification_text=qualification, needs_review=True, confidence="medium",
        pathways={"common": qualification, "limits": {}, "routes": [route], "reference": reference},
        **kwargs,
    )
    post.full_clean(exclude=["notification"])
    return post


def professional_scope(name, clause):
    """Bind only explicitly recognized wording. No duty assumptions from title alone."""
    if name == "Junior Full Stack Engineer" and "professional experience" in clause:
        return {"area": "professional", "no_interns": "internships do not count" in clause}
    mapping = {
        "Senior Full Stack Engineer": ("full-stack development", "fullstack"),
        "Front-End Engineer": ("front-end development", "frontend"),
        "Data Engineer": ("data engineering", "data"),
        "AI/ML Engineer": ("ML or AI engineering", "ml"),
        "Technology Officer": ("software engineering", "software"),
        "Senior QA/QC Engineer": ("software testing and quality assurance", "testing"),
    }
    if name not in mapping or mapping[name][0] not in clause:
        return None
    scope = {"area": mapping[name][1]}
    for area, duty, phrase in (
        ("software", "lead", "as a tech lead or architect of production systems"),
        ("testing", "automation", "of test automation for web applications and APIs in production"),
    ):
        match = re.search(r"including at least (\d+) years? " + re.escape(phrase), clause)
        if area == scope["area"] and match:
            scope.update(duty=duty, duty_years=int(match[1]))
    return scope


def _technical(notice, text):
    table = re.search(r"Upper Age\s+(.*?)\s+Total\s+(\d+)\s+Educational Qualification "
                      r"\(common to all posts\): (.*?) Selection Process:", text)
    _require(table)
    rows, total, common = table.groups()
    pattern = re.compile(
        r"(\d+) ([A-Za-z][A-Za-z /-]+?) (\d+) (Rs\.[\d,]+ [–-] Rs\.[\d,]+) (\d+) years"
    )
    entries = pattern.findall(rows)
    _require(entries and not pattern.sub("", rows).strip())
    _require(sum(int(row[2]) for row in entries) == int(total))
    _require(len(set(row[1] for row in entries)) == len(entries))
    # The first essential clause spans two pages, interrupted by the file number
    # and a floating text block containing the dates.
    text = re.sub(r"MAU61-OPCS0CNTE\(APPT\)/\d+/\d{4}-HR I/\d+/\d{4} ", "", text)
    text = re.sub(r"dt\.[\d.]+ to dt\.[\d.]+ The details are ", "", text)
    sections = list(re.finditer(
        r"(\d+)\. ([A-Za-z][A-Za-z /-]+?) \((\d+) Posts?\) \1\.1 Experience "
        r"\(Essential\): (At least (\d+) years? .*?) \1\.2 Desirable", text
    ))
    _require(len(sections) == len(entries))
    posts = []
    for index, (row, section) in enumerate(zip(entries, sections), 1):
        number, name, seats, salary, age = row
        _require(number == str(index) and row[:3] == section.groups()[:3])
        _require(int(age) > 0 and int(seats) > 0 and "MAU61" not in section[4])
        route = {"label": section[4], "years": int(section[5])}
        scope = professional_scope(name, section[4])
        if scope:
            route["scope"] = scope
        posts.append(_post(
            notice, name, int(seats), common,
            route,
            f"Page 1 lists an upper age of {age}. Age cutoff and concessions need verification. "
            f"Check section {number}.1 and the role-specific skills in section {number}.",
            age_max=int(age), salary=salary, description="APCRDA contract · Amaravati",
        ))
    return posts


def _legal(notice, text):
    row = re.search(
        r"1 Assistant Manager- ?Legal (\d+) (Bachelor[’']s degree in Law .*?\.) "
        r"(Required experience .*? are essential\.) .*? (Required to furnish .*? details\.)", text
    )
    _require(row and f"({row[1]}) Assistant Manager-Legal" in text)
    _require(len(re.findall(r"\d+ Assistant Manager- ?Legal \d+", text)) == 1)
    salary = re.search(r"fixed monthly consolidated pay of (Rs\.[\d,.]+) will be offered", text)
    _require(salary and "Contract Tenure: One Year" in text and int(row[1]) > 0)
    return [_post(
        notice, "Assistant Manager-Legal", int(row[1]), row[2], {"label": row[3]},
        f"Page 1. {row[4]} Verify age and qualifying experience. "
        "The one-year contract term on page 5 is not a minimum experience requirement.",
        salary=salary[1], description="APCRDA contract · Legal Division, Amaravati",
    )]


def extract_contracts(notice):
    text = _clean(notice.raw_text)
    _require("APCRDA, Amaravati on contract basis" in text)
    if "Educational Qualification (common to all posts)" in text:
        return _technical(notice, text)
    if "Assistant Manager-Legal in the Legal Division" in text:
        return _legal(notice, text)
    raise IngestionError("apcrda_structure_unverified")
