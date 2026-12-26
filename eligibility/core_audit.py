"""Rebuild staff checks from verified source bytes. No candidate or alert writes."""
from collections import Counter
from hashlib import sha256

from django.core.exceptions import ValidationError

from eligibility import core_rosters, counsel
from eligibility.core_checks import Facts, railway_checks, role_checks, sbi_checks, specialist_checks
from eligibility.core_checks import junior_associate_checks, po_checks, upsc_selection
from eligibility.pathways import valid_pathways
from recruitment.core import REGISTRY
from recruitment.ingestion import core_evidence, railway_annexures, railway_faq
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.base import ScrapedItem
from recruitment.ingestion.sbi_registration import CAMPAIGNS, PO, PO_SOURCE
from recruitment.ingestion.upsc_rss import URL as RSS_URL, reconcile
from recruitment.models import Notification
from recruitment.validators import MAX_PDF_BYTES, pdf_location

SBI = "CRPD/SCO/2026-27/32"
JA = "CRPD/CR/2026-27/17"
JA_SOURCE = "https://sbi.bank.in/documents/77530/57941334/21082026_JA%2B2026%2B-%2BDetailed%2BAd%2B-%2BHindi.pdf/935be45b-8796-77d0-0701-eecc6ba02abe"
UPSC_AD = "https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-Engl-241226.pdf"
UPSC_LISTING = "https://cms.upsc.gov.in/advertisements/"
RAIL_RELEASES = {
    "06/2026": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2321873&lang=2&r=&reg=48",
    "08/2026": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2329071&lang=1&reg=48",
}


def receipt_categories(receipt):
    categories = dict(receipt.get("categories", {}))
    categories["UPSC"] = dict(categories.get("UPSC", {}))
    upsc = categories["UPSC"]
    for field in ("indexed_ad", "ad_listing", "counsel_listing"):
        upsc.pop(field, None)
    feed = upsc.get("rss", {})
    conflicts = reconcile(receipt.get("sources", []), feed)["conflicts"]
    rows = [r for r in receipt.get("sources", []) if r.get("source") == "UPSC_FEED"]
    window = {}
    if len(rows) == 1 and rows[0].get("status") in ("partial", "success"):
        window = rows[0].get("listing_window", {})
    for number, url, field in ((15, counsel.URL, "counsel_listing"), (16, UPSC_AD, "ad_listing")):
        key = f"{number}/2026"
        ad = window.get("advertisements", {}).get(key, {})
        if key in conflicts or (ad and ad.get("english") != url):
            continue
        if window.get("links", {}).get(url) == [UPSC_LISTING]:
            upsc[field] = UPSC_LISTING
        elif (feed.get("url") == RSS_URL and feed.get("status") == "listing_only"
              and feed.get("advertisements", {}).get(f"Advertisement No. {number} - 2026") == url):
            upsc[field] = RSS_URL
    if "ad_listing" in upsc:
        upsc["indexed_ad"] = UPSC_AD
    return categories


INDEXED = {
    "SCO/2026-27/28": ("https://sbi.bank.in/documents/77530/57941334/HN%2BSECURITY%2BSBI%2B-%2BCRPD-SCO-2026-27_28%2B-%2BHindi%2B%281%29.pdf/0badfcb4-7a93-b311-cd9f-6da105468b10",
                       "2026-11-25", ("security-manager", "security-deputy")),
    "SCO/2026-27/29": ("https://sbi.bank.in/documents/77530/57941334/HN%2BFIRE%2BSBI%2B-%2BCRPD-SCO-2026-27_29%2B-%2BHindi.pdf/a2c40cd3-10f7-bd2b-c63b-60dfa80be788",
                       "2026-11-25", ("fire",)),
    "SCO/2026-27/31": ("https://sbi.bank.in/documents/77530/57941334/20112026_Final_ADV_CRPD_SCO_2026-27_31.pdf/30ed8874-9669-c1eb-17bd-e8e4dfe534bb",
                       "2026-12-10", ("data-chief", "data-manager", "data-deputy")),
}
SBI_SOURCE = ("https://sbi.bank.in/documents/77530/57941334/"
              "30112026_Detail_%2BADV_CRPD_SCO_2026_27_32.pdf/d805baf5-13d7-3374-429c-f72596f259b1")


def rebuild(record):
    with pdf_location(record.pdf_path).open("rb") as handle:
        content = handle.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES or sha256(content).hexdigest() != record.content_hash:
        raise IngestionError("stored_digest_mismatch")
    notice, posts = prepare_item(ScrapedItem(
        title=record.title, url=record.url, pdf_url=record.url, source_code=record.source.code,
        published_on=record.published_on, last_date=record.last_date,
        closing_time=record.closing_time, apply_url=record.apply_url,
    ), content)
    if not notice.raw_text or notice.raw_text != record.raw_text:
        raise IngestionError("stored_text_mismatch")
    pages = [" ".join(p.split()) for p in notice.raw_text.split("\f")]
    for post in posts:
        if post.post_name == core_evidence.PLACEHOLDER:
            if not core_evidence.supplements.summary(record.source.code, notice.content_hash, pages):
                raise IngestionError("unclassified_document")
            return notice, []
        if (not valid_pathways(post.pathways) or not post.source_page
                or not 1 <= post.source_page <= len(pages) or not post.source_clause
                or " ".join(post.source_clause.split()) not in pages[post.source_page-1]):
            raise IngestionError("unverified_clause")
    return notice, posts


def audit(categories, facts=None, *, details=False):
    supplied = facts or {}
    results, failures, checked = {}, [], []
    counts = {a.category: Counter() for a in REGISTRY.values()}
    verified = {}
    records = Notification.objects.filter(
        source__code__in=REGISTRY, ingested_by="scraper", review_state="pending",
    ).select_related("source").order_by("pk")
    for record in records.iterator(chunk_size=10):
        code = record.source.code
        category = REGISTRY[code].category
        try:
            notice, posts = rebuild(record)
        except (OSError, ValidationError, ValueError, RuntimeError, IngestionError) as exc:
            failures.append({"notice": record.pk, "reason": getattr(exc, "code", None) or "invalid_evidence"})
            counts[category]["failed"] += 1
            continue
        verified.setdefault(code, set()).add(record.content_hash)
        counts[category]["documents"] += 1
        if not posts:
            counts[category]["supplements"] += 1
        pages = [" ".join(page.split()) for page in notice.raw_text.split("\f")]
        for index, post in enumerate(posts, 1):
            try:
                roster = core_rosters.stored(notice.content_hash, index, post, pages)
            except (ValueError, IndexError, IngestionError):
                failures.append({"notice": record.pk, "role": index, "reason": "roster_mismatch"})
                roster = None
            checked.append((code, record.pk, notice, index, post, roster))
        # Keep per-role memory bounded when processing long documents.
        notice.raw_text = None

    def add(key, category, name, url, checks, evidence, **extra):
        counts[category][evidence] += 1
        roster = extra.pop("roster", None) if evidence in ("drafts", "annexure_b") else core_rosters.indexed(key)
        if roster:
            counts[category]["roster_rows" if "vertical" in roster or "units" in roster
                             else "partial_roster_rows"] += 1
        if details:
            if key in supplied:
                checks.update(core_rosters.screen(roster, supplied[key], category))
            results[key] = {
                "category": category, "role": name, "source": url, "evidence": evidence,
                "review_required": True, "checks": checks, "original_roster": roster, **extra,
            }

    for code, pk, notice, index, post, roster in checked:
        key = f"{pk}/{index}"
        checks = role_checks(notice, post, supplied.get(key, Facts()), verified[code])
        add(key, REGISTRY[code].category, post.post_name, notice.url, checks, "drafts",
            sha256=notice.content_hash, page=post.source_page, reference=post.pathways["reference"],
            roster=roster, remaining=post.pathways["common"])
    listing = categories.get("UPSC", {}).get("counsel_listing")
    if listing in (UPSC_LISTING, RSS_URL):
        # The candidate service already evaluates the complete legal experience routes.
        # This indexed reference extends the independent seat audit only.
        add("UPSC/15/2026/26121501212", "UPSC", counsel.POST, counsel.URL,
            {"legal qualification and service evidence": None}, "indexed_original",
            listing=listing, original_close_ist=f"{counsel.CUTOFF.isoformat()}T18:00:00")
    if categories.get("UPSC", {}).get("indexed_ad") == UPSC_AD:
        for vacancy, title in (("26121601426", "Junior Scientific Officer (Psychology)"),
                               ("26121602126", "Veterinary Officer")):
            key = "UPSC/16/2026/" + vacancy
            add(key, "UPSC", title, UPSC_AD, upsc_selection(supplied.get(key, Facts()), vacancy),
                "indexed_original", listing=categories["UPSC"]["ad_listing"], original_close_ist="2027-02-03T18:00:00")
    railway = categories.get("Railway", {}).get("supporting_faqs", {})
    annexures = categories.get("Railway", {}).get("annexures", {})
    je_status = categories.get("Railway", {}).get("je_document", {}).get("status")
    for cen, (filename, expected, _, end, page) in railway_faq.EDITIONS.items():
        if cen == "04/2026" and (je_status == "replacement_requires_review"
                                 or categories.get("Railway", {}).get("je_review_required")):
            failures.append({"cen": cen, "reason": "je_replacement_requires_review"})
            counts["Railway"]["failed"] += 1
            continue
        roster = railway_annexures.verified_roster(cen, annexures.get(cen))
        if roster:
            key = "CEN-" + cen
            closing = railway_annexures.EDITIONS[cen][4]
            checks = railway_checks(cen, closing, supplied.get(key, Facts()), detailed=True)
            add(key, "Railway", key, railway_annexures.url(cen), checks, "annexure_b",
                roster=roster, sha256=annexures[cen]["sha256"], original_close=closing)
            continue
        if cen in annexures and cen in railway_annexures.EDITIONS:
            # A changed edition must never inherit the old FAQ's criteria or dates.
            failures.append({"cen": cen, "reason": "annexure_unverified"})
            counts["Railway"]["failed"] += 1
            continue
        entry = railway.get(cen, {})
        url = f"https://{railway_faq.HOST}/assets/forms/{filename}"
        if (expected and entry.get("status") == "verified_original" and entry.get("sha256") == expected
                and entry.get("url") == url and entry.get("original_close_ist") == end + "T23:59:00"):
            key = "CEN-" + cen
            add(key, "Railway", key, url, railway_checks(cen, end, supplied.get(key, Facts())),
                "faq_only", page=page, sha256=expected,
                reservation_pages={"03": [1, 7, 8], "04": [2, 4, 5, 7], "05": [2, 4, 5, 7],
                                   "06": [2, 4, 5, 6, 7], "08": [4], "09": [3, 7, 8, 10, 13]}[cen[:2]],
                **({"graduation_source": RAIL_RELEASES[cen]} if cen in RAIL_RELEASES else {}))
        else:
            counts["Railway"]["missing_faq"] += 1
    registrations = categories.get("Banking", {}).get("sbi_registrations", {})
    # A closed original is a staff reference, independent of today's registration availability.
    if details:
        entry = registrations.get(PO, {})
        matched = (entry.get("status") == "registration_only" and PO in entry.get("title", "")
                   and entry.get("url") == "https://ibpsreg.ibps.in/" + CAMPAIGNS["PO/2026-27/09"])
        facts_for_po = supplied.get(PO, Facts())
        roster = core_rosters.indexed(PO)
        checks = po_checks(facts_for_po)
        if PO in supplied:
            checks.update(core_rosters.screen(roster, facts_for_po, "Banking"))
            if facts_for_po.claim_pwbd and facts_for_po.po_disability_group:
                checks["original subgroup allocation"] = roster["pwbd_breakdown"][facts_for_po.po_disability_group] > 0
        results[PO] = {
            "category": "Banking", "role": "SBI Probationary Officer", "source": PO_SOURCE,
            "review_required": True, "evidence": "archived_index_only", "checks": checks,
            "original_roster": roster, "original_close": "2026-07-08",
            "observed_registration_close": entry.get("closing") if matched else None,
            "registration_verified": matched, "included_in_daily_counts": False,
        }
    entry = registrations.get(JA, {})
    if (entry.get("status") == "registration_only" and JA in entry.get("title", "")
            and entry.get("url") == "https://ibpsreg.ibps.in/" + CAMPAIGNS["CR/2026-27/17"]
            and entry.get("opening") == "2026-08-11" and entry.get("closing") == "2026-08-31"):
        add(JA, "Banking", "SBI Junior Associates", JA_SOURCE,
            junior_associate_checks(supplied.get(JA, Facts())), "indexed_original",
            original_close="2026-08-31", observed_registration_close=entry["closing"])
    for campaign, (url, original, roles) in INDEXED.items():
        number = "CRPD/" + campaign
        entry = registrations.get(number, {})
        if (entry.get("status") != "registration_only" or number not in entry.get("title", "")
                or entry.get("url") != "https://ibpsreg.ibps.in/" + CAMPAIGNS[campaign]):
            continue
        for role in roles:
            key = number + "/" + role
            add(key, "Banking", "SBI " + role, url,
                specialist_checks(supplied.get(key, Facts()), role), "indexed_original",
                original_close=original, observed_registration_close=entry.get("closing"),
                deadline_conflict=entry.get("closing") != original)
    entry = registrations.get(SBI, {})
    if (entry.get("status") == "registration_only" and SBI in entry.get("title", "")
            and entry.get("url") == "https://ibpsreg.ibps.in/sbirajmoct26/index.php"):
        add(SBI, "Banking", "SBI Rajbhasha Adhikari", SBI_SOURCE,
            sbi_checks(supplied.get(SBI, Facts())), "indexed_original",
            original_close="2026-12-20", observed_registration_close=entry.get("closing"),
            deadline_conflict=entry.get("closing") != "2026-12-20")
    if supplied.keys() - results.keys():
        raise ValueError("Facts require an available evidence key")
    return {"scope": "pending evidence only", "counts": counts, "failures": failures,
            "review_required": True, **({"roles": results} if details else {})}
