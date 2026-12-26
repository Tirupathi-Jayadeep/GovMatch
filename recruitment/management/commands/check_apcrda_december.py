"""Replay the December 2026 review against exact official evidence in local development."""
from datetime import date, time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from recruitment.ingestion.http import SafeHTTPClient
from recruitment.ingestion.pdf import download_pdf
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.scrapers.apcrda import APCRDAScraper
from recruitment.models import Notification, PreparationResource, Source
from recruitment.review import publish_notification

# Independent comparison with APCRDA careers and the two official PDFs on 22 December.
# Page one of each PDF supplies the position and seat counts.
REVIEWS = {
    "APCRDA Contract Notification 12/2026": (
        "c5d316ac2cc15d49ee9620783361c4a077cd628f2c1d521b910828841a8e9bd0", 28,
        [
            ("Technology Officer", 1, 50, 10),
            ("Senior Full Stack Engineer", 1, 40, 5),
            ("Front-End Engineer", 1, 40, 4),
            ("Data Engineer", 2, 40, 4),
            ("AI/ML Engineer", 2, 40, 4),
            ("Junior Full Stack Engineer", 2, 30, 1),
            ("Senior QA/QC Engineer", 1, 40, 5),
        ],
    ),
    "APCRDA Contract Notification 13/2026": (
        "a2075ad98a71c56591f3238cb2f085993a6c79bf2637a1502bb348a21bba8bfd", 23,
        [("Assistant Manager-Legal", 2, None, None)],
    ),
}


def require(condition):
    if not condition:
        raise CommandError("Evidence, deadline or review state changed. Repeat independent review.")


def fetch(client):
    scraper = APCRDAScraper(client)
    items = scraper.scrape()
    require(not scraper.errors and {i.title for i in items} == set(REVIEWS))
    evidence = []
    for item in items:
        digest, day, expected = REVIEWS[item.title]
        notice, posts = prepare_item(item, download_pdf(client, item.pdf_url))
        require(notice.content_hash == digest and notice.last_date == date(2026, 12, day)
                and notice.closing_time == time(23, 59) and notice.availability == "Open"
                and notice.apply_url == "https://crda.ap.gov.in/Careers/General/login")
        require([(p.post_name, p.vacancies, p.age_max, p.pathways["routes"][0].get("years"))
                 for p in posts] == expected)
        evidence.append((notice, posts))
    return evidence


def fields(obj, ignore):
    return {f.name: getattr(obj, f.attname) for f in obj._meta.concrete_fields
            if not f.primary_key and f.name not in ignore}


@transaction.atomic
def review_local(evidence, *, apply=False):
    require(settings.DB_IS_LOCAL and settings.ENVIRONMENT == "development")
    source = Source.objects.select_for_update().get(code="APCRDA")
    results = []
    for original, expected in evidence:
        notice = Notification.objects.select_for_update().get(
            source=source, ingestion_key=original.ingestion_key,
        )
        excluded = {"source", "pdf_path", "last_verified"}
        require(fields(original, excluded) == fields(notice, excluded)
                and notice.pdf_path and not notice.revisions.exists())
        posts = list(notice.posts.select_for_update().order_by("pk"))
        require(len(posts) == len(expected))
        for post, reference in zip(posts, expected):
            require(fields(post, {"notification"}) == fields(reference, {"notification"}))
            require(not post.resources.exists())
            technical = post.age_max is not None
            if technical:
                route = post.pathways["routes"][0]
                route["degrees"] = ["BE", "BTech", "ME", "MTech", "MS", "MCA", "MSc"]
                route["branches"] = ["Computer Science", "IT", "Electronics"]
                post.pathways["reference"] += " Related disciplines require individual review."
            post.needs_review = False
            post.confidence = "high"
            post.full_clean()
            post.save(update_fields=["pathways", "needs_review", "confidence"])
        approved = publish_notification(notice.pk)
        # Use the persisted timestamp and JSON representation candidates will read.
        approved.refresh_from_db()
        for index, post in enumerate(posts, 1):
            post.notification = approved
            technical = post.age_max is not None
            resource = PreparationResource(
                post=post, url=approved.url, kind="guide",
                title=(f"{post.post_name} — screening, practical and interview stages"
                       if technical else "Legal role — case history and responsibilities"),
                section=(f"Page 1 selection process and section {index} for role requirements"
                         if technical else "Pages 1–5, experience, case details and responsibilities"),
            )
            resource.verify()
            resource.save()
        results.append((approved.pk, len(posts), approved.review_fingerprint()))
    if not apply:
        transaction.set_rollback(True)
    return results


class Command(BaseCommand):
    help = "Check the two reviewed APCRDA contracts. Defaults to transaction rollback."

    def add_arguments(self, parser):
        parser.add_argument("--apply-local", action="store_true")

    def handle(self, *args, **options):
        with SafeHTTPClient() as client:
            evidence = fetch(client)
        for pk, count, fingerprint in review_local(evidence, apply=options["apply_local"]):
            mode = "Local discovery" if options["apply_local"] else "Rolled back"
            self.stdout.write(f"{mode} · notice {pk} · {count} conditional roles · {fingerprint}")
