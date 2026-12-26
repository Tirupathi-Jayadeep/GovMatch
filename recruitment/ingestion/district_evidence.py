"""Reviewed December district packets. Never use display dates as deadlines."""
from dataclasses import dataclass
from datetime import date, time
from hashlib import sha256

from django.conf import settings
from django.core.management.base import CommandError
from django.db import transaction

from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.districts import Chittoor
from recruitment.models import Notification, Post, Source
from recruitment.validators import MAX_PDF_BYTES, pdf_location


@dataclass(frozen=True)
class Evidence:
    source: str
    documents: tuple[tuple[str, str], ...]
    deadline: str | None
    finding: str
    publication_blocker: str = ""


def packet(source, folder, docs, deadline, finding, *, publication_blocker=""):
    base = f"https://cdn.s3waas.gov.in/s3{folder}/uploads/2026/12/"
    return Evidence("AP_" + source, tuple((base + name + ".pdf", digest)
                                         for name, digest in docs), deadline, finding,
                    publication_blocker)


CHITTOOR = packet("CHITTOOR", "33e75ff09dd601bbe69f351039152189", [
    ("17974926517805", "5a8287f096f86d5cea9706858a1d0e59b2904b608d225a80644b87e996b4efde"),
    ("17974926632207", "7ec98669606c838768b4ae65d6239735fc339688f29f8b36b3903fdcdd9002dd"),
], "2026-12-31T17:00:00+05:30", "One Stop Centre scheme contracts, pp. 1–2. "
    "Age date conflict with application form p. 1. Confirm concessions and employer.")
PACKETS = (
    CHITTOOR,
    packet("KAKINADA", "c74d97b01eae257e44aa9d5bade97baf", [
        ("17976803855381", "feeb30f7330aa7ccdc25ea40e068afdbf46c23a50f5a228c77998a0bf743026c"),
    ], None, "GGH cardiologist (1), monthly remuneration. DM/DNB Cardiology and registration. "
        "Walk-in 28 December 2026 at 11:00 IST, p. 1. Verify engagement and reporting time.",
        publication_blocker=(
            "The Kakinada PDF ends during instruction 5. Obtain a complete official version "
            "and confirm appointment terms and reporting instructions before publication."
        )),
    packet("ANNAMAYYA", "1be3bc32e6564055d5ca3e5a354acbef", [
        ("17969855478806", "7bef7243e986c19af7c9cc401bcd5a1b5bcf0036cc63430124971e366f370836"),
        ("17969855912329", "d326439e76cb27f186240cd821c4c8953365e6c8e3e9cd7035de3e6b661f2209"),
    ], "2026-12-20", "ASHA (39 rural, 2 urban). Schedule p. 1. Verify engagement and extensions."),
    packet("TIRUPATI", "ca8155f4d27f205953f9d3d7974bdd70", [
        ("17968170231789", "c7e50fd2a06f16ff3a2855b9742373d0fca0a387c05a1b1cecd430f960a6b3c2"),
        ("17968170566587", "4b4fa902c9f3e0d670e575bc8a74704b8574596d1572705254fe492e597e9406"),
        ("17968171069823", "c9c0c934bad5f4f439b0f9e4c6a9617ce78fb75acc6417f3b043a1db44c68a9a"),
    ], "2026-12-18T17:00:00+05:30", "Mission Vatsalya pp. 1–3. Contract Chowkidar, Ayah, ANM, "
        "Social Worker and Assistant cum DEO. Exclude outsourced helper. Verify part-time teacher, "
        "conflicting gender and postal instructions."),
    packet("KURNOOL", "7f24d240521d99071c93af3917215ef7", [
        ("17973340073907", "0c0ad2d4031a24b3d6ace777789a7db538f9824ed6fdebad150025d060e3504c"),
    ], "2026-12-19T17:00:00+05:30", "ICPS pp. 2–4. Contract Ayah and Chowkidar, part-time "
        "Educator. Verify employer. Exclude outsourced Cook."),
    packet("KRISHNA", "c399862d3b9d6b76c8436e924a68c45b", [
        ("17978515897015", "96b4ca55c5146441c08fd7a52b65c50ae6fabab6320683caf8256ec8f7117d52"),
        ("17978521569487", "899a35ef618debffd823553877f86c31499f2d12cdd65e1f9d293ef06298b1ab"),
    ], "2026-12-24T17:00:00+05:30", "ASHA (26 rural, 2 urban). District Health Society. "
        "Supplement pp. 1 and 4. Verify appointment type and conflicting rural age and marital "
        "conditions in the application form."),
)


def publication_blocker(content_hash):
    """A mirror can reuse incomplete bytes. A replacement PDF needs its own review."""
    return next((record.publication_blocker for record in PACKETS
                 if record.documents[0][1] == content_hash), "")


def require(condition, message="District evidence differs from the reviewed packet."):
    if not condition:
        raise CommandError(message)


def identify(notice):
    record = next((r for r in PACKETS if r.source == notice.source.code
                   and r.documents[0] == (notice.url, notice.content_hash)), None)
    require(record and notice.pdf_path)
    path = pdf_location(notice.pdf_path)
    require(path.stat().st_size <= MAX_PDF_BYTES
            and sha256(path.read_bytes()).hexdigest() == notice.content_hash)
    return record


def check_listing_packet(item, primary, client):
    """Compare pinned companion bytes even when ingestion sees an unchanged notice."""
    packet = next((r for r in PACKETS if item.source_code == r.source
                   and item.url == r.documents[0][0]), None)
    if not packet:
        return 0
    if not primary or sha256(primary).hexdigest() != packet.documents[0][1]:
        raise IngestionError("district_primary_changed")
    if item.supplementary != tuple(url for url, _ in packet.documents[1:]):
        raise IngestionError("district_attachments_changed")
    for url, digest in packet.documents[1:]:
        if sha256(download_pdf(client, url)).hexdigest() != digest:
            raise IngestionError("district_companion_changed")
    return len(packet.documents)


def verify_documents(record, client):
    for url, digest in record.documents:
        content = download_pdf(client, url)
        require(sha256(content).hexdigest() == digest, f"Changed official document {url}")
        if url == record.documents[0][0]:
            primary = content
    return primary


ROLES = (
    ("Psycho-Social Counselor", "Kuppam", 1, "Women General", 20000,
     "Professional degree or diploma in psychology, psychiatry or neurosciences and a health "
     "sector background. Three years in district health projects is preferred.", None),
    ("Case Worker", "Kuppam and Chittoor, one each", 2, "Women General", 19500,
     "Bachelor's in law, social work, social sciences or psychology. Three years in relevant "
     "women-focused government or non-government projects or programmes.", 3),
    ("Multi-Purpose Staff (Helper)", "Kuppam and Chittoor, one each", 2, "BC-C 1, BC-E 1", 13000,
     "Literacy and relevant knowledge or experience. High school or equivalent preferred.", None),
    ("Security Guard / Night Guard", "Kuppam", 1, "BC-A 1", 15000,
     "Two years of security work in government or a reputable district or state organisation. "
     "Former military or paramilitary service preferred.", 2),
)


def chittoor_posts(notice):
    for index, (name, site, count, quota, salary, clause, years) in enumerate(ROLES, 1):
        route = {"label": clause}
        if years:
            route["years"] = years
        yield Post(
            notification=notice, post_name=name, vacancies=count, salary=f"Rs. {salary:,}",
            description=f"One Stop Centre scheme contract · {site} · {quota}. "
                        f"Application form {CHITTOOR.documents[1][0]}",
            qualification_text=clause, gender_restriction="female", age_min=25, age_max=42,
            needs_review=True, confidence="medium",
            pathways={
                "common": f"Women only. Verify allocation ({quota}) and concessions.",
                "reference": f"Notice p. 1 row {index}, p. 2 clauses III–VI. Ages 25–42 on "
                             "1 Dec 2026 in notice but 1 Jan 2026 on form p. 1. Confirm with issuer.",
                "limits": {}, "routes": [route],
            },
        )


def reviewed_chittoor_posts(notice):
    """Preserve the original staging format for comparison before applying these corrections."""
    for post in chittoor_posts(notice):
        route = post.pathways["routes"][0]
        if post.post_name == "Security Guard / Night Guard":
            route["label"] = (
                "At least two years as security personnel in government or a reputed organisation "
                "at district or state level. Retired military or paramilitary personnel preferred."
            )
            route["scope"] = {"area": "security_staff"}
        elif post.post_name == "Case Worker":
            route["scope"] = {"area": "women_projects"}
        elif post.post_name == "Psycho-Social Counselor":
            route["label"] = (
                "Professional degree or diploma in psychology, psychiatry or neurosciences "
                "and a health sector background. At least three years in a district-level "
                "government or non-government health project is preferred."
            )
        post.qualification_text = route["label"]
        post.pathways["age_references"] = {
            "Signed notice": "2026-12-01", "Application form": "2026-01-01",
        }
        if post.post_name in {"Multi-Purpose Staff (Helper)", "Security Guard / Night Guard"}:
            post.pathways["common"] += (
                " The role heading and form specify women but the criteria say any person. "
                "Confirm with the district office."
            )
        post.description = post.description.split("Application form ")[0].strip()
        post.confidence = "high"
        post.needs_review = False
        yield post


def chittoor_form(notice):
    if (notice.review_state == "approved" and notice.is_current
            and notice.status in ("new", "reviewed")
            and (notice.url, notice.content_hash) == CHITTOOR.documents[0]
            and notice.last_date == date(2026, 12, 31) and notice.closing_time == time(17)
            and notice.source and notice.source.code == CHITTOOR.source
            and notice.source.last_ingestion_status not in {"partial", "failed", "blocked"}):
        return CHITTOOR.documents[1][0]
    return None


def age_scenarios(post, dob):
    """Reviewer-only comparisons of two dated claims, before any age concessions."""
    from eligibility.evaluator import Evaluator

    n = post.notification
    if (not dob or (n.url, n.content_hash) != CHITTOOR.documents[0]
            or n.age_cutoff_date or (post.age_min, post.age_max) != (25, 42)
            or post.post_name not in {r[0] for r in ROLES}
            or (CHITTOOR.documents[1][0] not in (post.description or "")
                and post.pathways.get("age_references") != {
                    "Signed notice": "2026-12-01", "Application form": "2026-01-01",
                })):
        return []
    comparisons = []
    for (url, _), label, cutoff in zip(
        CHITTOOR.documents, ("Signed notice", "Application form"),
        (date(2026, 12, 1), date(2026, 1, 1)), strict=True,
    ):
        age = Evaluator._compute_age(dob, cutoff)
        comparisons.append(dict(label=label, url=url, cutoff=cutoff, age=age,
                                within=post.age_min <= age <= post.age_max))
    return comparisons


def comparable(obj, exclude):
    return {f.name: getattr(obj, f.attname) for f in obj._meta.concrete_fields
            if not f.primary_key and f.name not in exclude}


def stage_chittoor(pk, client):
    require(settings.DB_IS_LOCAL and settings.ENVIRONMENT == "development",
            "Staging requires local development.")
    scraper = Chittoor(client)
    items = [i for i in scraper.scrape() if i.url == CHITTOOR.documents[0][0]]
    require(not scraper.errors and len(items) == 1
            and items[0].supplementary == (CHITTOOR.documents[1][0],))
    original, placeholders = prepare_item(items[0], verify_documents(CHITTOOR, client))
    with transaction.atomic():
        source = Source.objects.select_for_update().get(code=CHITTOOR.source)
        notice = Notification.objects.select_for_update().get(pk=pk, source=source)
        require(identify(notice) == CHITTOOR and not notice.revisions.exists())
        excluded = {"source", "pdf_path"}
        require(comparable(notice, excluded) == comparable(original, excluded))
        current = list(notice.posts.select_for_update())
        require(len(current) == 1 and not current[0].resources.exists()
                and comparable(current[0], {"notification"}) ==
                comparable(placeholders[0], {"notification"}))
        notice.last_date, notice.closing_time = date(2026, 12, 31), time(17)
        notice.full_clean()
        notice.save(update_fields=["last_date", "closing_time"])
        for index, post in enumerate(chittoor_posts(notice)):
            if index == 0:
                for field, value in comparable(post, {"notification"}).items():
                    setattr(current[0], field, value)
                post = current[0]
            post.full_clean()
            post.save(force_update=index == 0, force_insert=index != 0)
