"""Historical IBPS qualification clauses. Keep older cutoffs separate from current cycles."""
from datetime import date, datetime

from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.ibps_tables import RURAL_ROWS, SPECIALIST_ROWS
from recruitment.models import Post


EDITIONS = {
    "41a3e9b66b54fe66c658ccd84bc1d24605ea91c9cf6f9f8ae1c11c71ba763ba7": "SPL XV",
    "b8da28e01e2e43704eea9e68cf6287b0c46e2a83857061fa314c5f8accb3eccb": "RRBs XIV",
    "2fc6cb5f95416aa37886374e382f4f326b185ae691fc1d1a7ada04baa6483c8b": "RRBs XIV",
    "105d4b733abe36ee6296dd08b85b71396047c8c12db1bac7608e9552f296ef22": "CSA XV",
    "23316972303e25423a1b0d1d52452383fb29a1a7ceac40e8e8db556bb050f669": "PO/MT XV",
}


def stage(notice, pages):
    cycle = EDITIONS.get(notice.content_hash)
    if not cycle or len(pages) < 17:
        raise IngestionError("ibps_prior_missing")
    flat = [" ".join(p.split()) for p in pages]
    rural = cycle == "RRBs XIV"
    month = 9 if rural else 8 if cycle == "CSA XV" else 7
    notice.age_cutoff_date = date(2025, month, 1)
    qualification_cutoff = date(2025, month, 21)
    # CRP RRBs XIV extension (601382…), p. 1 changes registration and payment only.
    notice.last_date = date(2025, 9, 28) if rural else qualification_cutoff
    if f"21.{month:02}.2025" not in flat[0]:
        raise IngestionError("ibps_prior_window")
    if rural:
        rows = [(16 if i < 6 else 17, name, scale, years)
                for i, (_, name, scale, years) in enumerate(RURAL_ROWS)]
    elif cycle == "SPL XV":
        rows = [(p-1, name, scale, years) for p, name, scale, years in SPECIALIST_ROWS]
    else:
        rows = [(14 if month == 8 else 13, "A Degree (Graduation)", 0, 0)]
    posts = []
    for i, (page, marker, scale, years) in enumerate(rows):
        _, found, tail = flat[page-1].partition(marker)
        if not found:
            raise IngestionError("ibps_prior_row")
        stop = ""
        if i+1 < len(rows) and rows[i+1][0] == page:
            stop = rows[i+1][1]
        elif i == len(rows)-1 and len(rows) > 1:
            stop = " Note: i." if rural else " * * In case of dual"
        if stop:
            tail, found, _ = tail.partition(stop)
            if not found:
                raise IngestionError("ibps_prior_boundary")
        clause = (marker + tail).removesuffix("Officer Scale-II Specialist Officers (Manager) ").strip()
        if rural:
            low, high = [(18, 28), (18, 30), (21, 32), (21, 40)][scale]
        else:
            low, high = 20, 28 if month == 8 else 30
        first = f"02.{month:02}.{2025-high}"
        last = f"01.{month:02}.{2025-low}"
        if not all(v in flat[7 if rural else 5] for v in (first, last)):
            raise IngestionError("ibps_prior_age")
        title = marker.removesuffix(" Certified Associate").removesuffix(" Degree")
        if len(rows) == 1:
            title = "Customer Service Associate" if month == 8 else "Probationary Officer / Management Trainee"
        if rural and 3 <= i <= 8:
            title = "Scale II · " + title
        description = (f"Historical registration 1–21 {notice.last_date:%B %Y}. "
                       "Reconcile extensions and exam accommodations before use.")
        if rural:
            description += " Registration and payment extended to 28 September 2025. Qualification cutoff unchanged."
        if cycle == "SPL XV" and i == 1:
            description += " Continued on PDF p. 13 · " + flat[12].partition(rows[2][1])[0]
        pathways = {
            "dob_windows": {"base": [datetime.strptime(v, "%d.%m.%Y").date().isoformat()
                                     for v in (first, last)]},
            "reference": f"IBPS {cycle} PDF p. {page}", "limits": {},
            "qualification_cutoff": qualification_cutoff.isoformat(),
            "common": (f"Base DOB {first} through {last}. Verify age exceptions, nationality, "
                       "certificates, local language and any alternative routes in this edition."),
            "routes": [{"label": clause if len(clause) <= 600 else f"Check all conditions on p. {page}.",
                        **({"years": years} if years else {})}],
        }
        if years:
            pathways["experience_cutoff"] = qualification_cutoff.isoformat()
        posts.append(Post(
            notification=notice, post_name=f"{cycle} · {title}", age_min=low, age_max=high,
            description=description, source_page=page, source_clause=clause,
            qualification_text=f"Historical terms on p. {page}.",
            experience=f"{years} years after qualification" if years else None,
            needs_review=True, confidence="medium", pathways=pathways,
        ))
    return posts
