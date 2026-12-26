"""Backfill only new duty tags from unchanged, pending APCRDA evidence."""

from copy import deepcopy
from hashlib import sha256

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from recruitment.ingestion.apcrda import extract_contracts
from recruitment.ingestion.pdf import extract_text
from recruitment.models import Notification, Post
from recruitment.validators import pdf_location


def changes(notice, posts):
    data = pdf_location(notice.pdf_path).read_bytes()
    if sha256(data).hexdigest() != notice.content_hash or extract_text(data) != notice.raw_text:
        raise CommandError(f"Notice {notice.pk} has changed evidence.")
    expected = {p.post_name: p for p in extract_contracts(notice)}
    if len(posts) != len(expected) or {p.post_name for p in posts} != set(expected):
        raise CommandError(f"Notice {notice.pk} has changed posts.")
    for post in posts:
        candidate = expected[post.post_name]
        if not post.needs_review or post.confidence != "medium":
            continue
        if post.pathways == candidate.pathways:
            continue
        prior = deepcopy(candidate.pathways)
        for route in prior["routes"]:
            route.pop("scope", None)
        if prior != post.pathways:
            raise CommandError(f"Post {post.pk} has edited requirements.")
        yield post, candidate.pathways


class Command(BaseCommand):
    help = "Preview duty tags on pending APCRDA posts. Use --apply to save them."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        notices = Notification.objects.filter(
            source__code="APCRDA", review_state="pending", ingested_by="scraper", is_current=True,
        )
        count = 0
        for pk in list(notices.order_by("pk").values_list("pk", flat=True)):
            posts = list(Post.objects.select_for_update().filter(notification_id=pk).order_by("pk"))
            notice = notices.select_for_update(of=("self",)).get(pk=pk)
            if notice.revisions.exclude(review_state="rejected").exists():
                continue
            for post, pathways in changes(notice, posts):
                if options["apply"]:
                    post.pathways = pathways
                    post.full_clean()
                    post.save(update_fields=["pathways"])
                count += 1
                self.stdout.write(f"Notice {pk}, post {post.pk} — {post.post_name}")
        action = "Updated" if options["apply"] else "Would update"
        self.stdout.write(f"{action} {count} pending post(s).")
