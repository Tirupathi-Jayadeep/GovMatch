"""Rehearse the district decisions without touching production profiles or HTTP."""
from datetime import date, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import reverse

from accounts.models import Profile, User
from eligibility.pathways import valid_pathways
from eligibility.tracking import track_post
from notifications.models import Alert
from notifications.services import process_recruitment_alerts, process_reminders
from recruitment.ingestion import district_evidence as evidence
from recruitment.ingestion.persistence import persist_item
from recruitment.ingestion.scrapers.districts import Chittoor, DistrictItem, Kakinada
from recruitment.management.commands.review_district_december import apply_packet, live_packet
from recruitment.models import PreparationResource, Source
from recruitment.test_ingestion import IngestionFixtures


@override_settings(DB_IS_LOCAL=True, ENVIRONMENT="development")
class ReviewTests(IngestionFixtures):
    @override_settings(INGESTION_ENABLED_SOURCES=["AP_CHITTOOR"])
    def test_unchanged_main_pdf_with_replaced_form_under_same_link(self):
        from dataclasses import replace
        from hashlib import sha256
        from recruitment.ingestion.runner import run_ingestion

        primary, form = evidence.CHITTOOR.documents
        pinned = replace(evidence.CHITTOOR, documents=(
            (primary[0], sha256(self.pdf).hexdigest()), (form[0], sha256(b"form").hexdigest()),
        ))
        item = DistrictItem(
            title="One Stop Centre", url=primary[0], pdf_url=primary[0],
            source_code=pinned.source, supplementary=(form[0],),
            listing_start=date(2026, 12, 21), listing_end=date(2026, 12, 31),
        )
        with (
            patch.object(Chittoor, "scrape", return_value=[item]),
            patch.object(evidence, "PACKETS", (pinned,)),
            patch("recruitment.ingestion.runner.download_pdf", return_value=self.pdf),
            patch.object(evidence, "download_pdf", side_effect=[b"form", b"changed"]),
        ):
            first, = run_ingestion(client_factory=self.http_client)
            self.assertEqual(first["verified_district_files"], 2)
            second, = run_ingestion(client_factory=self.http_client)
            self.assertEqual(second["duplicate"], 1)
            self.assertEqual(second["status"], "partial")
            self.assertEqual(second["error_codes"], ["district_companion_changed"])
            item.supplementary = ()
            third, = run_ingestion(client_factory=self.http_client)
            self.assertEqual(third["error_codes"], ["district_attachments_changed"])

    def packet(self, district):
        contract = district == "chittoor"
        scraper = Chittoor if contract else Kakinada
        record = evidence.CHITTOOR if contract else evidence.PACKETS[1]
        source = Source.objects.create(
            name=district, code=record.source, base_url=scraper.base_url,
            notifications_url=scraper.notices_url,
        )
        files = ["chain21/cdn.s3waas.gov.in/chittoor-pdf",
                 "chain21-attachments/cdn.s3waas.gov.in/chittoor-1"] if contract else [
                     "parentfiles21/cdn.s3waas.gov.in/hospital-repeat"]
        root = settings.BASE_DIR / "research/r16/priority/local"
        if not all((root / name).is_file() for name in files):
            self.skipTest("Private district packets unavailable")
        docs = {doc[0]: (root / name).read_bytes()
                for doc, name in zip(record.documents, files, strict=True)}
        primary = record.documents[0][0]
        item = DistrictItem(
            title=district, url=primary, source_code=record.source, pdf_url=primary,
            supplementary=tuple(list(docs)[1:]), listing_start=date(2026, 12, 21 if contract else 20),
            listing_end=date(2026, 12, 31 if contract else 27),
        )
        _, notice = persist_item(source, item, docs[primary])

        def scrape(instance):
            instance.window = {"rows": 1}
            return [item]

        with patch.object(scraper, "scrape", scrape), self.http_client() as client, patch.object(
            evidence, "download_pdf", side_effect=lambda _, url: docs[url]
        ):
            if contract:
                evidence.stage_chittoor(notice.pk, client)
            checked = live_packet(client, district)
            docs[list(docs)[-1]] += b"changed"
            with self.assertRaises(CommandError):
                live_packet(client, district)
        notice.refresh_from_db()
        return notice, checked

    def test_incomplete_pdf_cannot_be_approved_by_changing_review_flags(self):
        from django.core.exceptions import ValidationError
        from recruitment.readiness import readiness
        from recruitment.review import publish_notification

        notice, checked = self.packet("kakinada")
        apply_packet(notice.pk, *checked, commit=True)
        notice.posts.update(needs_review=False, confidence="high")
        notice.refresh_from_db()
        posts = list(notice.posts.all())
        self.assertEqual(readiness(notice, posts)["blockers"], [checked[0].publication_blocker])
        with self.assertRaisesMessage(ValidationError, "ends during instruction 5"):
            publish_notification(notice.pk)
        notice.refresh_from_db()
        self.assertEqual(notice.review_state, "pending")
        notice.url = "https://kakinada.ap.gov.in/notice/mirror/"
        self.assertIn(checked[0].publication_blocker, readiness(notice, posts)["blockers"])
        notice.content_hash = "a" * 64
        self.assertNotIn(checked[0].publication_blocker, readiness(notice, posts)["blockers"])
        self.assertIn("Stored PDF differs", " ".join(
            readiness(notice, posts, verify_file=True)["blockers"]))

    def test_kakinada_stays_pending_without_application_deadline(self):
        notice, checked = self.packet("kakinada")
        apply_packet(notice.pk, *checked, commit=True)
        notice.refresh_from_db()
        self.assertEqual(notice.review_state, "pending")
        self.assertIsNone(notice.last_date)
        post = notice.posts.get()
        self.assertEqual(post.post_name, "Cardiologist")
        self.assertTrue(post.needs_review)
        self.assertIn("11:00 IST", post.description)
        self.assertEqual([r["degrees"] for r in post.pathways["routes"]], [["DM"], ["DNB"]])
        self.assertEqual(self.client.get(reverse("recruitment:post", args=[post.pk])).status_code, 404)
        with self.assertRaises(CommandError):
            apply_packet(notice.pk, *checked, commit=True)

    @patch("django.utils.timezone.now", return_value=datetime(
        2026, 12, 23, 12, tzinfo=ZoneInfo("Asia/Kolkata")))
    def test_chittoor_review_and_conditional_discovery(self, now):
        notice, checked = self.packet("chittoor")
        self.assertFalse(apply_packet(notice.pk, *checked)["committed"])
        notice.refresh_from_db()
        self.assertEqual(notice.review_state, "pending")
        self.assertFalse(PreparationResource.objects.exists())
        role = notice.posts.get(post_name="Case Worker")
        role.vacancies = 5
        role.save()
        with self.assertRaises(CommandError):
            apply_packet(notice.pk, *checked, commit=True)
        role.vacancies = 2
        role.save()
        self.assertEqual(apply_packet(notice.pk, *checked, commit=True)["seats"], 6)
        notice.refresh_from_db()
        self.assertIsNone(notice.age_cutoff_date)
        self.assertEqual(PreparationResource.objects.count(), 4)
        self.assertFalse(Alert.objects.exists())
        with self.assertRaises(CommandError):
            apply_packet(notice.pk, *checked, commit=True)
        self.assertContains(self.client.get(reverse("recruitment:detail", args=[notice.pk])),
                            evidence.CHITTOOR.documents[1][0])
        user = User.objects.create_user(email="district@example.invalid", password=None)
        self.client.force_login(user)
        profile = Profile.objects.create(
            user=user, dob=date(2001, 1, 2), gender="female",
            work_history=[{"area": "women_projects", "kind": "professional",
                           "start": "2022-01-01", "end": "2024-12-31"}],
        )
        url = reverse("eligibility:discover")
        page = self.client.get(url)
        self.assertEqual(page.context["counts"], {"eligible": 0, "not_eligible": 0, "check": 4})
        self.assertContains(page, "age 24, outside")
        self.assertContains(page, "age 25, within")
        self.assertContains(page, "Retired military")
        filtered = self.client.get(url, {"profile": profile.pk, "service_only": "on"})
        self.assertEqual([r["name"] for r in filtered.context["page_obj"]], ["Case Worker"])
        self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 4)
        self.assertEqual(Alert.objects.filter(type="new_check").count(), 4)
        result = track_post(user, profile.pk, role.pk, "applied")
        self.assertContains(self.client.get(reverse("eligibility:tracking", args=[result.pk])),
                            "oral interview")
        now.return_value = datetime(2026, 12, 31, 16, 59, tzinfo=ZoneInfo("Asia/Kolkata"))
        self.client.force_login(user)
        self.assertContains(self.client.get(url), "Case Worker")
        self.assertEqual(process_reminders()["created"], 1)
        now.return_value = now.return_value.replace(hour=17, minute=0)
        self.assertNotContains(self.client.get(url), "Case Worker")
        self.assertEqual(process_reminders()["created"], 0)

    @override_settings(INGESTION_ENABLED_SOURCES=["AP_CHITTOOR"])
    @patch("django.utils.timezone.now", return_value=datetime(
        2026, 12, 23, 12, tzinfo=ZoneInfo("Asia/Kolkata")))
    def test_missing_open_listing_requires_review_but_is_not_a_cancellation(self, now):
        from recruitment.ingestion.runner import run_ingestion

        notice, checked = self.packet("chittoor")
        apply_packet(notice.pk, *checked, commit=True)

        def empty(instance):
            instance.window = {"rows": 0, "verified_empty": True}
            return []

        with patch.object(Chittoor, "scrape", empty):
            warning, = run_ingestion(client_factory=self.http_client)
            self.assertEqual(warning["error_codes"], ["district_open_notice_missing"])
            self.assertEqual(warning["missing_open_notices"], 1)
            notice.refresh_from_db()
            self.assertEqual(notice.status, "new")
            page = self.client.get(reverse("recruitment:detail", args=[notice.pk]))
            self.assertContains(page, "attachments need review")
            self.assertNotContains(page, "Download the district application form")
            now.return_value = datetime(2026, 12, 31, 17, tzinfo=ZoneInfo("Asia/Kolkata"))
            expired, = run_ingestion(client_factory=self.http_client)
            self.assertEqual(expired["status"], "success")

    def test_invalid_age_claims(self):
        rules = {"reference": "page 1", "common": "Terms", "limits": {}, "routes": [{"label": "Role"}]}
        for values in [{"notice": "2026-12-01"}, {"notice": "2026-12-01", "form": "2026-12-01"},
                       {"notice": "2026-12-01", "form": "2026-02-30"}]:
            self.assertFalse(valid_pathways(rules | {"age_references": values}))
