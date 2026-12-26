from dataclasses import replace
from datetime import date, time
from hashlib import sha256
from unittest.mock import patch

from django.core.management.base import CommandError
from django.test import override_settings

from recruitment.ingestion import district_evidence as evidence
from recruitment.ingestion.persistence import persist_item
from recruitment.ingestion.scrapers.districts import DistrictItem
from recruitment.models import Source
from recruitment.test_ingestion import IngestionFixtures


class StagingTests(IngestionFixtures):
    def test_age_dates_can_reverse_the_preliminary_result(self):
        from recruitment.models import Notification

        url, digest = evidence.CHITTOOR.documents[0]
        notice = Notification(url=url, content_hash=digest)
        role = next(evidence.chittoor_posts(notice))
        for dob, expected in (
            (date(1983, 12, 1), [False, True]), (date(1983, 12, 2), [True, True]),
            (date(2001, 1, 1), [True, True]), (date(2001, 1, 2), [True, False]),
            (date(2001, 12, 2), [False, False]),
        ):
            with self.subTest(dob=dob):
                self.assertEqual([r["within"] for r in evidence.age_scenarios(role, dob)], expected)
        notice.content_hash = "changed"
        self.assertEqual(evidence.age_scenarios(role, dob), [])

    @override_settings(DB_IS_LOCAL=True, ENVIRONMENT="development")
    def test_chittoor_requires_both_documents_and_unchanged_placeholder(self):
        main, form = evidence.CHITTOOR.documents
        packet = replace(evidence.CHITTOOR, documents=(
            (main[0], sha256(self.pdf).hexdigest()), (form[0], sha256(b"form").hexdigest()),
        ))
        source = Source.objects.create(name="Chittoor", code=packet.source)
        item = DistrictItem(
            title="One Stop Centre", url=main[0], pdf_url=main[0], source_code=packet.source,
            supplementary=(form[0],), listing_start=date(2026, 12, 21),
            listing_end=date(2026, 12, 31),
        )
        _, notice = persist_item(source, item, self.pdf)
        with (
            patch.object(evidence, "CHITTOOR", packet),
            patch.object(evidence, "PACKETS", (packet,)),
            patch.object(evidence.Chittoor, "scrape", return_value=[item]),
            patch.object(evidence, "download_pdf", side_effect=[self.pdf, b"wrong", self.pdf, b"form"]),
            self.http_client() as client,
        ):
            with self.assertRaises(CommandError):
                evidence.stage_chittoor(notice.pk, client)
            self.assertEqual(notice.posts.count(), 1)
            evidence.stage_chittoor(notice.pk, client)
        notice.refresh_from_db()
        self.assertEqual((notice.last_date, notice.closing_time), (date(2026, 12, 31), time(17)))
        self.assertIsNone(notice.age_cutoff_date)
        self.assertEqual(notice.review_state, "pending")
        self.assertEqual(notice.posts.filter(needs_review=True).count(), 4)
        self.assertEqual(sum(p.vacancies for p in notice.posts.all()), 6)
        self.assertEqual(persist_item(source, item, self.pdf)[0], "duplicate")
