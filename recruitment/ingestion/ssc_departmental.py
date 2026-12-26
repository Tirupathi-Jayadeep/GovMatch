"""Grade C LDCE original. Apply corrections separately against verified companion hashes."""
from datetime import date, time

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

URL = "https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/Notice_of_STENO-LDC_2026.pdf"
DIGEST = "7cd76e377ba0b4b909d32b0c7c731724dafd32d5cbd8af63a9fb5b0a6a60bf15"
# Cadre, table heading, original page, seats, base months, competitive-entry continuous months.
SERVICES = (
    ("CSSS", "Central Secretariat Stenographers Service (CSSS)", 7, 287, 72, 60),
    ("IFS", "Indian Foreign Service Branch(B) Stenographers Service", 8, 8, 72, None),
    ("AFHQ", "Armed Forces Headquarters Stenographers Service", 8, 14, 36, 24),
    ("RBSS", "Railway Board Secretariat Stenographers Service", 8, 8, 72, 60),
    ("ECI", "Election Commission of India Stenographers Service", 9, 1, 36, 24),
    ("CVC", "Central Vigilance Commission", 9, 2, 60, None),
)


def stage(notice, pages):
    if notice.url != URL or notice.content_hash != DIGEST or len(pages) != 39:
        raise IngestionError("ssc_parent_edition")
    flat = [" ".join(p.split()) for p in pages]
    if "17.11.2026 to 08.12.2026" not in flat[0] or "210 61 16 287" not in flat[1]:
        raise IngestionError("ssc_parent_header")
    notice.published_on = date(2026, 11, 17)
    notice.last_date = date(2026, 12, 8)
    notice.closing_time = time(23)
    posts = []
    for i, (code, name, page, seats, months, continuous) in enumerate(SERVICES):
        _, found, rest = flat[page-1].partition(name)
        if not found:
            raise IngestionError("ssc_cadre_row")
        marker, endpage = SERVICES[i+1][1:3] if i+1 < len(SERVICES) else ("31. Reservation", page)
        text = rest if page == endpage else flat[endpage-1]
        before, found, _ = text.partition(marker)
        if not found:
            raise IngestionError("ssc_cadre_end")
        clause = (name + (before if page == endpage else rest)).strip()
        description = ("Original terms only. Check the 22 December online extension and "
                       "separate printed-copy deadlines. ")
        if endpage != page:
            description += f"Continued on p. {endpage} · {before.strip()}"
        common = "Grade D departmental examination. Check service type, appointment, lien and cadre."
        if code == "CSSS":
            common += " Apply the 24 December addendum only to the specified direct recruits."
        if code == "AFHQ":
            common += " The corrigendum moves the service cutoff to 1 July 2026."
        if code in ("ECI", "CVC"):
            common += " Inclusion depends on resolution of recruitment rules (p. 1)."
        if code in ("IFS", "RBSS"):
            common += " Earlier regular appointees may have different service thresholds."
        routes = [{"label": f"Check the {months}-month base requirement and service type on p. {page}."}]
        if continuous:
            routes.append({"label": f"For competitive entry check the {months}-month result interval "
                             f"and {continuous} months of approved continuous service."})
        posts.append(Post(
            notification=notice, post_name=f"{code} · Grade C departmental stenographer",
            vacancies=seats, needs_review=True, confidence="medium",
            description=description, qualification_text=common, source_page=page, source_clause=clause,
            pathways={"common": common, "routes": routes, "limits": {},
                      "reference": f"SSC Grade C LDCE 2026, pp. 1–2 and {page}–{endpage}."},
        ))
    return posts
