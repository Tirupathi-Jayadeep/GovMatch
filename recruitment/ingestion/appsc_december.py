"""Page-bound APPSC review drafts. Never evaluate unconfirmed exemptions."""
from datetime import date, time
import re

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

ENDOWMENTS = "e701b73db3d036b5eb5f5e525374bcbbda4d855efc2c58e3c7b6535d8ece6bc2"
LECTURERS = "75162b26396bc7f741849c9e03f32edae78c92c3e086fcffea7462163269ff62"
ORIGINALS = {ENDOWMENTS, LECTURERS}


def drafts(notice, pages):
    flat = [" ".join(p.split()) for p in pages]
    if notice.content_hash == ENDOWMENTS:
        if (len(flat) < 2 or "06 28-44" not in flat[0]
                or "28/12/2026 up to 11:59 P.M." not in flat[0]):
            raise IngestionError("appsc_endowments_window")
        clause, stop, _ = flat[1].partition("PARA-4:")
        if not stop or "5 years of practice" not in clause:
            raise IngestionError("appsc_endowments_clause")
        return [Post(
            notification=notice, post_name="Deputy Commissioner of Endowments",
            vacancies=6, age_min=28, age_max=44, experience="5 years of qualifying advocacy",
            description="30 Nov – 28 Dec 2026, 23:59 IST. Base age on 1 July 2026. "
                        "Review citizenship, service conditions, exceptions and reservation rules.",
            source_page=2, source_clause=clause.strip(), needs_review=True, confidence="medium",
            qualification_text="Verify five years of practice by 27 November 2026 and the p. 2 note.",
            pathways={"reference": "APPSC 29/2026 pp. 1–2", "limits": {},
                      "experience_cutoff": "2026-11-27", "qualification_cutoff": "2026-11-27",
                      "common": "Check the special service rule and certificates manually.",
                      "routes": [{"label": "Practice as an advocate in the Andhra Pradesh High Court "
                                           "or Supreme Court of India.", "years": 5}]},
        )]
    if (notice.content_hash != LECTURERS or len(flat) < 11 or
            "31/12/2026 up to 11:55 P.M." not in flat[0]):
        raise IngestionError("appsc_lecturer_window")
    rows = re.findall(r"\b(\d\d) ((?:Senior )?Lecturer in [^\d]+?) ((?:(?:\d\d|-) )*\d\d)\b(?! (?:Senior )?Lecturer|-44)",
                      flat[0] + " " + flat[1])
    # Numeric rows have two multi-zone counts, one statewide total, or six zones.
    starts = []
    for page in range(3, 12):
        for match in re.finditer(r"\b(\d+)\. (?:Senior )?Lecturer in ", flat[page-1]):
            starts.append((int(match[1]), page, match.start()))
    codes = list(range(1, 32))
    if [int(row[0]) for row in rows] != codes or [s[0] for s in starts] != codes:
        raise IngestionError("appsc_lecturer_codes")
    posts = []
    for (code, title, cells), (key, page, pos) in zip(rows, starts):
        width = 3 if key <= 7 else 1 if key <= 17 else 7
        counts = [int(x) if x != "-" else 0 for x in cells.split()[:width]]
        if len(counts) != width or (width > 1 and sum(counts[:-1]) != counts[-1]):
            raise IngestionError("appsc_lecturer_zones")
        _, last, end = starts[key] if key < 31 else (32, page, len(flat[page-1]))
        clause = flat[page-1][pos:end if page == last else None].strip()
        continuation = ""
        if last != page:
            tail = flat[last-1][:end].removeprefix(f"{last} ").strip()
            # Page 11 emits the reservation section before the table continuation.
            if key == 30:
                tail = tail[tail.find("studied Urdu as First Language"):]
            if len(tail) < 5 or "PARA-4" in tail:
                raise IngestionError("appsc_lecturer_continuation")
            continuation = f" Continued on PDF page {last} · {tail}"
        posts.append(Post(
            notification=notice, post_name=f"{code} · {title}", vacancies=counts[-1],
            age_min=18, age_max=44, source_page=page, source_clause=clause,
            qualification_text=f"Subject and professional qualifications on PDF pp. {page}–{last}.",
            description="7–31 December 2026, 23:55 IST. Base age on 1 July 2026." + continuation,
            needs_review=True, confidence="medium",
            pathways={"reference": f"APPSC 30/2026, code {code}, pp. 1–2 and {page}–{last}.",
                      "qualification_cutoff": "2026-12-07", "experience_cutoff": "2026-12-07",
                      "common": "Verify marks concessions, allied subjects, locality and age relief.",
                      "routes": [{"label": "Check the complete subject clause and alternatives "
                                           "including language, methodology and test exemptions."}],
                      "limits": {}},
        ))
    if sum(p.vacancies for p in posts) != 160:
        raise IngestionError("appsc_lecturer_total")
    return posts


def stage(notice, pages):
    posts = drafts(notice, pages)
    lecturers = notice.content_hash == LECTURERS
    notice.age_cutoff_date = date(2026, 7, 1)
    notice.last_date = date(2026, 12, 31 if lecturers else 28)
    notice.closing_time = time(23, 55 if lecturers else 59)
    notice.published_on = date(2026, 12, 7) if lecturers else date(2026, 11, 27)
    return posts
