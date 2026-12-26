import httpx
from django.core.exceptions import ValidationError
from django.test import override_settings

from recruitment.ingestion.runner import run_ingestion
from recruitment.ingestion.scrapers.districts import DISTRICT_SCRAPERS
from recruitment.models import Notification
from recruitment.review import publish_notification
from recruitment.test_ingestion import IngestionFixtures


@override_settings(INGESTION_ENABLED_SOURCES=[s.source_code for s in DISTRICT_SCRAPERS])
class DistrictTests(IngestionFixtures):
    def test_group_expansion_is_opt_in_and_deduplicated(self):
        from config.environment import ingestion_sources

        codes = [s.source_code for s in DISTRICT_SCRAPERS]
        self.assertEqual(ingestion_sources(" , "), [])
        self.assertEqual(ingestion_sources("ssc,AP_KRISHNA"), ["SSC", "AP_KRISHNA"])
        self.assertEqual(ingestion_sources("APCRDA, ap_districts, AP_KRISHNA,AP_DISTRICTS"),
                         ["APCRDA", *codes])

    def test_legacy_hash_is_checked_against_text_and_not_pdf_bytes(self):
        import hashlib
        from recruitment.ingestion.persistence import persist_item
        from recruitment.models import LegacyImportRecord
        from recruitment.readiness import readiness
        from unittest.mock import patch

        _, notice = persist_item(self.source(), self.item(), self.pdf)
        notice.content_hash = hashlib.sha256(notice.raw_text.encode()).hexdigest()
        with patch.object(LegacyImportRecord.objects, "filter") as ledger:
            ledger.return_value.exists.return_value = True
            report = readiness(notice, list(notice.posts.all()), verify_file=True)
            self.assertFalse(any("differs" in msg for msg in report["blockers"]))
            self.assertTrue(any("Historical import" in msg for msg in report["blockers"]))
            notice.raw_text += "changed"
            report = readiness(notice, list(notice.posts.all()), verify_file=True)
            self.assertTrue(any("Imported text differs" in msg for msg in report["blockers"]))

    def client_for(self, html, heading="Recruitment"):
        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(204 if request.url.host.endswith(".ap.gov.in") else 404)
            if request.url.path.endswith(".pdf"):
                return self.response(request)
            return httpx.Response(200, text=f"<h1>{heading}</h1>" + html)
        return self.http_client(handler)

    def test_explicit_empty_and_missing_layout(self):
        for scraper in DISTRICT_SCRAPERS:
            response, = run_ingestion(
                source=scraper.source_code, client_factory=lambda: self.client_for(
                    "<p>Sorry. No Recruitment as of now</p>", scraper.heading
                )
            )
            self.assertEqual(response["empty_reason"], "explicit_empty")
            self.assertEqual(response["status"], "success")
        broken, = run_ingestion(source="AP_KRISHNA", client_factory=lambda: self.client_for(""))
        self.assertEqual(broken["status"], "failed")

    def test_each_district_accepts_only_its_own_attachments(self):
        from recruitment.ingestion.scrapers.districts import Krishna, Chittoor

        self.assertEqual(len({s.source_code for s in DISTRICT_SCRAPERS}), 24)
        self.assertEqual(len({s.folder for s in DISTRICT_SCRAPERS}), 24)
        for scraper in DISTRICT_SCRAPERS:
            with self.subTest(district=scraper.source_code):
                self.assertLessEqual(len(scraper.source_code), 16)
                html = """<table><tr><th>Title</th><th>Description</th><th>Start Date</th>
                    <th>End Date</th><th>File</th></tr>
                    <tr><td>Recruitment</td><td>New</td><td>01/12/2026</td><td>31/12/2026</td>
                    <td><a href="https://cdn.s3waas.gov.in/{}/uploads/2026/12/notice.pdf">
                    View</a></td></tr></table>"""
                foreign = Krishna if scraper is Chittoor else Chittoor
                for folder in (scraper.folder, foreign.folder):
                    with self.client_for(html.format(folder), scraper.heading) as client:
                        reader = scraper(client)
                        items = reader.scrape()
                        if folder == scraper.folder:
                            self.assertEqual([i.source_code for i in items], [scraper.source_code])
                        else:
                            self.assertFalse(items)
                            self.assertIn("district_unverified_row", reader.errors)

    def test_ntr_freeze_memo_is_not_a_vacancy_but_changed_packet_is_reviewed(self):
        from recruitment.ingestion.scrapers.districts import NTR

        base = f"https://cdn.s3waas.gov.in/{NTR.folder}/uploads/2026/07/"
        html = f"""<table><tr><th>Title</th><th>Description</th><th>Start Date</th>
            <th>End Date</th><th>File</th></tr>
            <tr><td>DCHS</td><td>3301035-FINO1-HROPDPP(RRD) freeze on recruitment</td>
            <td>22/07/2026</td><td>31/12/2026</td>
            <td><a href="{base}17847030406786.pdf">View</a>{{}}</td></tr></table>"""
        with self.client_for(html.format("")) as client:
            scraper = NTR(client)
            self.assertEqual(scraper.scrape(), [])
            self.assertEqual(scraper.window["excluded"], 1)
        with self.client_for(html.format(f'<a href="{base}extra.pdf">Update</a>')) as client:
            item, = NTR(client).scrape()
            self.assertEqual(item.supplementary, (base + "extra.pdf",))

    def test_listing_is_not_a_vacancy_or_application_deadline(self):
        html = """<table><tr><th>Title</th><th>Description</th><th>Start Date</th>
            <th>End Date</th><th>File</th></tr>
            <tr><td>Recruitment</td><td>New notice</td><td>01/12/2026</td><td>31/12/2026</td>
            <td><a href="https://cdn.s3waas.gov.in/s333e75ff09dd601bbe69f351039152189/uploads/2026/12/notice.pdf">View</a>
            </td></tr></table>"""
        result, = run_ingestion(source="AP_CHITTOOR", client_factory=lambda: self.client_for(html))
        self.assertEqual(result["created"], 1, result)
        notice = Notification.objects.get()
        self.assertIsNone(notice.last_date)
        self.assertIn("2026-12-31", notice.posts.get().description)
        notice.posts.update(needs_review=False, confidence="high")
        with self.assertRaisesMessage(ValidationError, "placeholder"):
            publish_notification(notice.pk)

    def test_empty_policy_only_on_direct_clean_ap_responses(self):
        for url, headers in [
            ("https://chittoor.ap.gov.in/", {"Retry-After": "1"}),
            ("https://chittoor.ap.gov.in/", {"Content-Length": "0"}),
            ("https://ssc.gov.in/", {}),
        ]:
            with self.http_client(lambda request: httpx.Response(204, headers=headers)) as client:
                self.assertFalse(client.robots_allowed(url))

    def test_tampered_source_and_unsupported_birth_windows_block_publication(self):
        from recruitment.ingestion.persistence import persist_item
        from recruitment.validators import pdf_location

        _, notice = persist_item(self.source(), self.item(), self.pdf)
        notice.posts.update(needs_review=False, confidence="high")
        pdf_location(notice.pdf_path).write_bytes(b"changed")
        with self.assertRaisesMessage(ValidationError, "differs"):
            publish_notification(notice.pk)
        pdf_location(notice.pdf_path).write_bytes(self.pdf)
        notice.title = "Selection Posts Phase-XIV/2026"
        notice.save()
        with self.assertRaisesMessage(ValidationError, "birth-date"):
            publish_notification(notice.pk)
