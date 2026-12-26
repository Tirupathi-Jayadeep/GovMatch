"""Review-only transcriptions of the original IBPS XVI cycle documents."""
from datetime import date

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

CLERK = "1c10773a0e692e0bfd7e0565724420ed4d05756420a88eb5805c684876c0f084"
OFFICER = "9379acfcad5750585ead182b5b0660fde89b324a8a2fa79dce9a9a9e69f73ebe"
ORIGINALS = {CLERK, OFFICER}


def extract(notice, pages):
    if notice.content_hash not in ORIGINALS:
        raise IngestionError("ibps_unknown_edition")
    clerk = notice.content_hash == CLERK
    month, maximum, page, fee_page = (8, 28, 15, 16) if clerk else (7, 30, 13, 15)
    start, end = date(2026, month, 1), date(2026, month, 21)
    earliest = date(2026 - maximum, month, 2)
    latest = date(2006, month, 1)
    flat = [" ".join(p.split()) for p in pages]
    window = "01.8.2026 to 21.08.2026" if clerk else "01-07-2026 to 21-07-2026"
    age = (f"Minimum: 20 years Maximum: {maximum} years i.e. A candidate must have been "
           f"born not earlier than {earliest:%d.%m.%Y} and not later than {latest:%d.%m.%Y}")
    if (len(flat) < fee_page or window not in flat[0] or age not in flat[5]
            or f"As on {end:%d.%m.%Y}" not in flat[page-1]
            or "Rs. 175/-" not in flat[fee_page-1] or "Rs. 850 /-" not in flat[fee_page-1]):
        raise IngestionError("ibps_evidence_incomplete")
    _, marker, rest = flat[page-1].partition("A Degree (Graduation)")
    if not marker or "Mark-sheet" not in rest or (clerk and "Army Special Certificate" not in rest):
        raise IngestionError("ibps_qualification_missing")
    routes = [{"label": "Recognised degree in any discipline or central government equivalent. "
                        "Verify graduate status and proof on registration."}]
    if clerk:
        routes.append({"label": "Matriculate ex-servicemen without the civil qualification. "
                       "Check Army Special Certificate or naval/air equivalent and 15 years of "
                       "service by 21 August 2026."})
    common = (f"Base DOB {earliest} through {latest} inclusive. Check citizenship, certificates "
              "and concessions on pp. 6–7 including SC/ST 5 years, OBC-NCL 3 and PwBD 10. "
              "Check military rules and permitted combinations separately. "
              f"Verify final result by {end} on p. {page+1}. ")
    if clerk:
        common += "Verify computer literacy, State/UT language and LLPT requirements."
    lower_fee = "SC/ST/PwBD/ESM/DESM" if clerk else "SC/ST/PwBD"
    return Post(
        notification=notice, needs_review=True, confidence="medium",
        post_name="Customer Service Associate XVI" if clerk else "Probationary Officer / Management Trainee XVI",
        description=(f"Original registration {start} through {end} (p. 1). Base age on {start}. "
                     f"Fee INR 175 for {lower_fee}, INR 850 otherwise, plus bank charges "
                     f"(p. {fee_page}). Reconcile later revisions before use."),
        source_clause=marker + rest, source_page=page, age_min=20, age_max=maximum,
        qualification_text=" ".join(route["label"] for route in routes),
        pathways={"reference": f"IBPS XVI, PDF pages 1, 6–7, {page}–{fee_page}.",
                  "dob_windows": {"base": [earliest.isoformat(), latest.isoformat()]},
                  "common": common, "routes": routes, "limits": {}},
    )
