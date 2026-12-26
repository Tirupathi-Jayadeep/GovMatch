"""Supplementary public registration dates. No form interaction or document inference."""
from datetime import datetime
import hashlib
import re

from selectolax.lexbor import LexborHTMLParser

from recruitment.ingestion.http import IngestionError, SafeHTTPClient


CAMPAIGNS = {
    "SCO/2026-27/32": "sbirajmoct26/index.php",
    "SCO/2026-27/31": "sbifteoct26/index.php",
    "SCO/2026-27/29": "sbiameoct26/index.php",
    "SCO/2026-27/28": "sbirscooct26/index.php",
    "CR/2026-27/17": "sbijajul26/index.php",
    "PO/2026-27/09": "sbipojun26/",
}

PO = "CRPD/PO/2026-27/09"
PO_SOURCE = "https://sbi.bank.in/documents/77530/57941334/18062026_1_Detailed_Adv.2026.pdf/1f1a9532-8a2f-6e59-08a0-616d62a497b1?download=true&t=1781759726353&version=1.0"
PO_ALTERNATE = "https://sbi.bank.in/csfile/18062026_1_Detailed_Adv.2026.pdf"


def observe_po(client_factory=SafeHTTPClient):
    """Watch published PDF locations when the careers index returns 404. Never apply rules."""
    from django.core.exceptions import ValidationError
    from recruitment.ingestion.core_evidence import read_pages
    from recruitment.validators import MAX_PDF_BYTES

    attempts = []
    with client_factory() as client:
        for url in (PO_SOURCE, PO_ALTERNATE):
            row = {"url": url, "status": "unavailable"}
            attempts.append(row)
            try:
                response = client.get(url, max_bytes=MAX_PDF_BYTES)
                if str(response.url) != url or response.status_code != 200:
                    raise IngestionError("campaign_origin_changed")
                pages, total = read_pages(response.content)
                text = " ".join(" ".join(pages).upper().split())
                numbers = set(re.findall(r"\bCRPD/PO/\d{4}-\d{2}/\d+\b", text))
                identified = (len(pages) == total and numbers == {PO}
                              and "PROBATIONARY OFFICERS" in text and "STATE BANK OF INDIA" in text)
                row.update(status="requires_review" if identified else "identity_unconfirmed",
                           sha256=hashlib.sha256(response.content).hexdigest(), pages=total)
                break
            except (IngestionError, ValidationError, RuntimeError, ValueError) as exc:
                row["reason"] = getattr(exc, "code", None) or "invalid_document"
                if row["reason"] != "http_not_found" or client.blocked:
                    break
    return attempts


ROOT = "https://ibpsreg.ibps.in/"
CAMPAIGN_LINK = re.compile(r"https://ibpsreg\.ibps\.in/(sbi[a-z0-9]{4,20})/(?:index\.php)?")


def public_listings(page):
    """Only use explicit SBI recruitment links on the verified IBPS homepage."""
    found = {}
    for link in page.css("a[href]"):
        url = link.attributes["href"].strip()
        match = CAMPAIGN_LINK.fullmatch(url)
        if not match:
            continue
        label = " ".join(link.text(separator=" ").split())
        if not re.match(r"^SBI\s+Recruitment\b", label, re.I):
            continue
        date_match = re.search(r"\bRegistration From (\d\d-[A-Za-z]{3}-\d{4})\b", label, re.I)
        if not date_match:
            continue
        try:
            opening = datetime.strptime(date_match[1], "%d-%b-%Y").date().isoformat()
        except ValueError:
            continue
        record = {"url": url, "opening": opening, "label": label[:240]}
        if match[1] in found and found[match[1]] != record:
            found[match[1]] = {"status": "conflict"}
        else:
            found[match[1]] = record
    return found


def registration(content, number):
    page = LexborHTMLParser(content)
    titles = page.css("title")
    if len(titles) != 1:
        raise IngestionError("missing_campaign_title")
    title = " ".join(titles[0].text().split())
    identities = re.findall(r"CRPD/[\w/-]+", title)
    if len(identities) != 1 or (number and identities != [number]):
        raise IngestionError("campaign_identity_mismatch")
    if not number and not re.fullmatch(r"CRPD/[A-Z0-9-]{1,16}/20\d{2}-\d{2}/\d{1,3}", identities[0]):
        raise IngestionError("campaign_identity_mismatch")
    dates = {}
    labels = {"commencement of online registration of application": "opening",
              "closure of registration of application": "closing"}
    for row in page.css("tr"):
        cells = [" ".join(c.text(separator=" ").split()) for c in row.css("td")]
        if len(cells) != 2 or cells[0].lower() not in labels:
            continue
        key = labels[cells[0].lower()]
        if key in dates:
            raise IngestionError("campaign_conflict")
        dates[key] = datetime.strptime(cells[1], "%d/%m/%Y").date().isoformat()
    if len(dates) != 2 or dates["opening"] > dates["closing"]:
        raise IngestionError("campaign_dates_missing")
    return {"title": title, "number": identities[0], **dates}


def observe(client_factory=SafeHTTPClient, *, listings=None):
    results = {}
    paths = {path.split("/")[0]: ("CRPD/" + campaign, ROOT + path) for campaign, path in CAMPAIGNS.items()}
    new = {}
    for slug, data in (listings or {}).items():
        match = CAMPAIGN_LINK.fullmatch(data.get("url", ""))
        if match and match[1] == slug and slug not in paths and len(new) < 10:
            new[slug] = (None, data["url"])
    with client_factory() as client:
        for slug, (number, url) in {**new, **paths}.items():
            row = {"url": url}
            key = number or "listing/" + slug
            results[key] = row
            try:
                response = client.get(url, max_bytes=1024 * 1024)
                if str(response.url) != url or response.status_code != 200:
                    raise IngestionError("campaign_origin_changed")
                parsed = registration(response.content, number)
                if slug in (listings or {}):
                    if parsed["opening"] != listings[slug].get("opening"):
                        raise IngestionError("opening_date_conflict")
                    row["listing"] = "https://www.ibps.in/"
                if not number:
                    if parsed["number"].removeprefix("CRPD/") in CAMPAIGNS or parsed["number"] in results:
                        raise IngestionError("duplicate_campaign")
                    results[parsed["number"]] = results.pop(key)
                row.update(parsed)
                row.update(status="registration_only", sha256=hashlib.sha256(response.content).hexdigest())
            except (ValueError, IngestionError) as exc:
                row.update(status="unavailable", reason=getattr(exc, "code", "invalid_registration"))
                if client.blocked or row["reason"] in {
                    "retry_later", "access_denied", "access_control_detected", "retry_exhausted",
                }:
                    break
    return results
