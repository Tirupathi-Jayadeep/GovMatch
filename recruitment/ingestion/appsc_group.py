"""Reviewed 37/2026 only. Pages 1–2 and 3–5 are joined by post code."""
import re

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post


def group_posts(notice, pages):
    if len(pages) < 5:
        raise IngestionError("appsc_pages_missing")
    flat = [" ".join(p.split()) for p in pages[:5]]
    posts = []
    for key in range(1, 31):
        code = f"{key:02}"
        table = flat[0 if key <= 13 else 1]
        pattern = rf"\b{code} ([A-Z][^\d]{{5,190}}?) (\d{{2,3}})( \(\d{{2}} CF\)| CF)?"
        if key <= 14:
            pattern += r" (\d{2})-(\d{2}) "
        else:
            boundary = f"{key+1:02} Junior" if key < 30 else "Total 249"
            pattern += " " + boundary
        row = re.search(pattern, table)
        if not row:
            raise IngestionError("appsc_post_boundary")
        name, count, carried = row[1], int(row[2]), row[3] or ""
        # The original page 2 table has a single merged age cell for 14 through 30.
        minimum, maximum = (int(row[4]), int(row[5])) if key <= 14 else (18, 44)
        if key == 14 and (minimum, maximum) != (18, 44):
            raise IngestionError("appsc_age_cell")
        page = 3 if key == 1 else 4 if key <= 11 else 5
        start = (code if key < 14 else "14 to 30") + " Must "
        before, found, after = flat[page-1].partition(start)
        if not found:
            raise IngestionError("appsc_qualification_boundary")
        if key not in (1, 11):
            end = (f" {key+1:02} Must " if key < 13 else " 14 to 30 Must "
                   if key == 13 else " Note: If the applicant")
            after, found, _ = after.partition(end)
            if not found:
                raise IngestionError("appsc_qualification_boundary")
        clause = "Must " + after
        if not after or len(clause) > 2500:
            raise IngestionError("appsc_qualification_length")
        if key in (11, 12, 13):
            if "Certificate Course" not in clause or " OR " not in clause:
                raise IngestionError("appsc_certificate_route")
            routes = [{"label": "Verify the specified degree and State Board certificate route."},
                      {"label": "Verify the alternative computer qualification and equivalence."}]
        else:
            routes = [{"label": clause}]
        common = ("Check nationality exceptions (p. 3), category, carried-forward seats and age "
                  "concessions (pp. 7–9), local status and qualification equivalence. "
                  "The screening test and main exam are described on p. 3. See p. 13 for fees.")
        if key == 7:
            common += " Physical standards and exceptions apply to this code on p. 6."
        description = (f"37/2026 · Original seats {count}{carried}. "
                       "Applications opened 10 November 2026. See the deadline extension. "
                       "Qualifications must be held on the detailed notice date.")
        posts.append(Post(
            notification=notice, post_name=f"{code} · {name}", vacancies=count,
            age_min=minimum, age_max=maximum, source_page=page, source_clause=clause,
            qualification_text=clause if len(clause) <= 500 else f"Full qualification clause on p. {page}.",
            description=description, needs_review=True, confidence="medium",
            pathways={"reference": f"APPSC 37/2026, post {code}, pp. 1–2 and {page}.",
                      "common": common, "routes": routes, "limits": {}},
        ))
    if (sum(p.vacancies for p in posts[:7]) != 471 or
            sum(p.vacancies for p in posts[7:]) != 249 or "GRAND TOTAL 720" not in flat[1]):
        raise IngestionError("appsc_seat_total")
    return posts
