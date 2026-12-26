"""Replay the Chittoor contract review or stage the incomplete Kakinada walk-in."""
from datetime import date, time

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from recruitment.deadlines import ist_now
from recruitment.ingestion import district_evidence as evidence
from recruitment.ingestion.district_evidence import comparable, identify, require, verify_documents
from recruitment.ingestion.http import IngestionError, SafeHTTPClient
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.districts import Chittoor, Kakinada
from recruitment.models import Notification, Post, PreparationResource, Source
from recruitment.review import publish_notification


def cardiologist(notice):
    terms = ("DM or DNB in Cardiology from a recognized medical institution. "
             "Applicable Medical Council or NMC registration required.")
    return Post(
        notification=notice, post_name="Cardiologist", vacancies=1, salary="Rs. 3,00,000 per month",
        qualification_text=terms, confidence="medium", needs_review=True,
        description=(
            "Government General Hospital, Kakinada. Walk-in on 28 December 2026 at 11:00 IST "
            "in the Superintendent's office. Confirm reporting arrangements before travel. "
            "Bring originals, one set of self-attested copies, CV, SSC or birth proof, MBBS "
            "degree and marks, specialist qualification, registration, experience certificates "
            "if any, Aadhaar and recent passport photos."
        ),
        pathways={
            "common": terms, "limits": {},
            "routes": [{"label": f"{degree} in Cardiology", "degrees": [degree],
                        "branches": ["Cardiology"]} for degree in ("DM", "DNB")],
            "reference": (
                "Rc.No.5140/E1/2026 p. 1. Instruction 5 is incomplete. Verify the full "
                "selection terms, employer, appointment type, age, tenure and reporting time. "
                "The display end date is not a submission deadline."
            ),
        },
    )


def live_packet(client, district):
    is_contract = district == "chittoor"
    packet = evidence.CHITTOOR if is_contract else next(
        x for x in evidence.PACKETS if x.source == "AP_KAKINADA"
    )
    scraper = (Chittoor if is_contract else Kakinada)(client)
    items = scraper.scrape()
    require(not scraper.errors and len(items) == 1 and scraper.window["rows"] == 1,
            "Review changes on the district board before proceeding.")
    item, = items
    require(item.source_code == packet.source and item.pdf_url == item.url
            and (item.url, *item.supplementary) == tuple(url for url, _ in packet.documents))
    dates = (21, 31) if is_contract else (20, 27)
    require((item.listing_start, item.listing_end) == tuple(date(2026, 12, d) for d in dates))
    original, placeholders = prepare_item(item, verify_documents(packet, client))
    if is_contract:
        original.last_date, original.closing_time = date(2026, 12, 31), time(17)
        placeholders = list(evidence.chittoor_posts(original))
    return packet, original, placeholders


@transaction.atomic
def apply_packet(pk, packet, original, expected, *, commit=False):
    require(settings.DB_IS_LOCAL and settings.ENVIRONMENT == "development",
            "Review requires local development.")
    source = Source.objects.select_for_update().get(code=packet.source, enabled=True)
    notice = Notification.objects.select_for_update().get(pk=pk, source=source)
    require(identify(notice) == packet and not notice.revisions.exists()
            and notice.review_state == "pending" and notice.is_current)
    excluded = {"source", "pdf_path"}
    require(comparable(notice, excluded) == comparable(original, excluded))
    posts = list(notice.posts.select_for_update().order_by("pk"))
    require(len(posts) == len(expected) and not PreparationResource.objects.filter(post__in=posts).exists())
    for post, previous in zip(posts, expected, strict=True):
        require(comparable(post, {"notification"}) == comparable(previous, {"notification"}))
    contract = packet == evidence.CHITTOOR
    now = ist_now()
    if contract:
        require((now.date(), now.time()) >= (date(2026, 12, 21), time(10))
                and not notice.expired(now.date(), now.time()))
        proposed = list(evidence.reviewed_chittoor_posts(notice))
    else:
        require(packet.source == "AP_KAKINADA")
        proposed = [cardiologist(notice)]
    for post, proposal in zip(posts, proposed, strict=True):
        for field, value in comparable(proposal, {"notification"}).items():
            setattr(post, field, value)
        post.full_clean()
        post.save(force_update=True)
    if contract:
        notice = publish_notification(pk)
        notice.refresh_from_db()
        for post in posts:
            post.notification = notice
            guide = PreparationResource(
                post=post, kind="guide", url=notice.url,
                title=f"{post.post_name} · oral interview and supporting evidence",
                section="Page 1 role criteria and pages 1–2 clauses II–VI",
            )
            guide.verify()
            guide.save()
    summary = {"notice": pk, "review": notice.review_state, "posts": len(posts),
               "seats": sum(post.vacancies for post in posts), "committed": commit}
    if not commit:
        transaction.set_rollback(True)
    return summary


class Command(BaseCommand):
    help = "Recheck live district evidence. Chittoor is conditional and Kakinada stays pending."

    def add_arguments(self, parser):
        parser.add_argument("district", choices=("chittoor", "kakinada"))
        parser.add_argument("--notice", type=int, required=True)
        parser.add_argument("--apply-local", action="store_true")

    def handle(self, *args, **options):
        import json

        try:
            with SafeHTTPClient() as client:
                packet = live_packet(client, options["district"])
            result = apply_packet(options["notice"], *packet, commit=options["apply_local"])
        except (IngestionError, ValidationError, OSError, ObjectDoesNotExist) as exc:
            raise CommandError("Cannot verify the district record or its source files.") from exc
        self.stdout.write(json.dumps(result))
