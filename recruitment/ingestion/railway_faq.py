"""Observe known RRB Apply FAQs separately from discovery of new CENs."""
from hashlib import sha256

from django.core.exceptions import ValidationError

from recruitment.ingestion.core_evidence import read_pages
from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.ingestion.pdf import download_pdf


HOST = "www.rrbapply.gov.in"
# Only these exact editions support the original dates. Revisions need fresh review.
EDITIONS = {
    "03/2026": (
        "FAQ_ENGLISH_SECTION_CONTROLLER.pdf",
        "99140ec317ce9e5c482a8ccdb74d0603ecd9274a81085ececa5c1861f8337702",
        "2026-07-15", "2026-08-14", 11,
    ),
    "04/2026": (
        "FAQ_CEN_04_2026_JE.pdf",
        "34519bab40a8d65882d7c70d7464cec75bafafd268c1b7b954b99f51444231fb",
        "2026-08-14", "2026-09-13", 1,
    ),
    "05/2026": (
        "FAQ_05_2026_PM.pdf",
        "c1da49fc6b1aeb57445226b028bd53bc52e5d18844ebd049b052b5427d07b66b",
        "2026-09-15", "2026-10-14", 1,
    ),
    # The linked filename says 07. The graduate FAQ itself repeatedly says 06.
    "06/2026": (
        "FAQs_CEN_07_2026_NTPC_G_English.pdf",
        "9c3fb7836620135fa8d6736ba267844489dafc2b4b00e51594c62ff797f8d584",
        "2026-10-08", "2026-11-06", 1,
    ),
    "07/2026": ("FAQ_07_2026_NTPC_UG.pdf", None, None, None, None),
    "08/2026": (
        "FAQs_Station_Master_CEN_08_2026_English.pdf",
        "afd80d8e7505b18115939b69ff5ab10bd43393ac084ebb583b834013886c0ef2",
        "2026-10-27", "2026-11-25", 6,
    ),
    "09/2026": (
        "FAQs_Isolated_CategoriesCEN_09_2026_English.pdf",
        "ec3953dee13bfc9b306f4cdce28b5edbcfb0c748c81f7fec33d0e0ecc8bfb6e7",
        "2026-11-05", "2026-12-04", 8,
    ),
}


def observe(client_factory=SafeHTTPClient):
    receipts = {}
    with client_factory() as client:
        for cen, (name, expected, start, end, page) in EDITIONS.items():
            url = f"https://{HOST}/assets/forms/{name}"
            row = receipts[cen] = {"url": url}
            try:
                content = download_pdf(client, url, allowed_hosts=(HOST,))
                row["sha256"] = sha256(content).hexdigest()
                if row["sha256"] != expected:
                    row["status"] = "changed"
                    continue
                pages, total = read_pages(content)
                if len(pages) < page or cen not in pages[0]:
                    raise IngestionError("faq_incomplete")
                text = " ".join(pages[page-1].split())
                index = text.lower().find("crucial date for educational qualification")
                if index < 0 and "waiting for final results" in text.lower():
                    index = max(0, text.lower().index("waiting for final results") - 120)
                if index < 0:
                    raise IngestionError("faq_clause_missing")
                row.update(status="verified_original", pages=total, original_opening=start,
                           original_close_ist=end + "T23:59:00", dates_page=1,
                           qualification_page=page, qualification_excerpt=text[index:index+450])
            except (IngestionError, ValidationError, ValueError, RuntimeError) as exc:
                row.update(status="unavailable", reason=getattr(exc, "code", None) or "invalid_faq")
                if client.blocked or row["reason"] in {"retry_later", "access_denied", "retry_exhausted"}:
                    break
    return receipts
