"""Read-only deadline reconciliation. Never infer a parent from matching titles."""
from datetime import date, datetime
from hashlib import sha256

from recruitment.ingestion import ibps_tables, supplements
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.pdf import extract_text

# These exact editions are paired in ibps_tables.stage and ibps_prior.stage.
RURAL_PARENTS = {
    "39c3932b2014fa728a88ec46e0a39235e6dd3aa18717f1af97cf24725e629966": (ibps_tables.RURAL, 2026),
    "60138292261c299c06c324d8a8dc99056de38d36922f347eb3ce32e31cb55d27": (
        "b8da28e01e2e43704eea9e68cf6287b0c46e2a83857061fa314c5f8accb3eccb", 2025,
    ),
}


def deadline_patch(original, amendment):
    parent, change = (sha256(data).hexdigest() for data in (original, amendment))
    if change not in RURAL_PARENTS or RURAL_PARENTS[change][0] != parent:
        raise IngestionError("unverified_amendment_pair")
    first = extract_text(original, preserve_pages=True).split("\f")[0]
    pages = extract_text(amendment, preserve_pages=True).split("\f")
    note = supplements.summary("IBPS_CRP", change, pages)
    year = RURAL_PARENTS[change][1]
    old = date(year, 9, 21)
    new = datetime.strptime(supplements.RURAL_EXTENSIONS[change], "%d.%m.%Y").date()
    if old.strftime("%d.%m.%Y") not in first or new <= old or new.year != year:
        raise IngestionError("inconsistent_amendment_dates")
    return dict(parent=parent, amendment=change, page=1, evidence=note,
                changes={"last_date": {"before": old, "after": new}},
                scope=["registration", "payment"], review_required=True)
