"""Phase 7 regressions: every network response is mocked, persistence is PostgreSQL."""

import io
import json
import socket
import tempfile
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pymupdf
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.contrib.auth.models import Permission
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile, User
from eligibility.services import evaluate_for_user
from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.extractor import (
    _extract_age_cutoff_date,
    _extract_degree,
    _extract_percentage,
    extract_posts,
)
from recruitment.ingestion.http import IngestionError, SafeHTTPClient, canonical_url
from recruitment.ingestion.pdf import download_pdf, extract_text
from recruitment.ingestion.persistence import persist_item
from recruitment.review import publish_notification
from recruitment.ingestion.runner import LOCK_KEY, run_ingestion
from recruitment.ingestion.scrapers import SCRAPERS
from recruitment.ingestion.scrapers.base import ScrapedItem
from recruitment.models import IngestionRun, Notification, Post, Source


def document(text=None):
    text = (
        text
        or "Recruitment Notification\nPost Name: Junior Engineer\nVacancies: 42\nAge as on 01.08.2026\nCandidates must be between 20 and 30 years.\nEducational Qualification: B.E. in Computer Science.\nMinimum marks: 60%."
    )
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), text)
        return pdf.tobytes()


@override_settings(
    INGESTION_CRAWL_DELAY=0,
    RECRUITMENT_SCOPE="extended",
    INGESTION_RETRIES=1,
    INGESTION_ENABLED_SOURCES=["SSC", "RRB", "IBPS", "TNPSC"],
)
class IngestionFixtures(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.override = override_settings(
            RECRUITMENT_PDF_ROOT=self.root / "pdfs", INGESTION_LOG_PATH=self.root / "ingestion.log"
        )
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.pdf = document()
        self.requests = []
        self.pause = Mock()

    def response(self, request):
        self.requests.append(request)
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if path == "/APCRDAV2/Views/Careers_View.aspx":
            from recruitment.test_apcrda import listing

            return httpx.Response(200, text=listing())
        if path.endswith("/portal/notice-boards"):
            return httpx.Response(200, json={
                "statusCode": "200", "paginate": {"currentPage": 1, "totalRecords": 1},
                "data": [{
                    "id": "abc", "headline": "Junior Engineer recruitment notification",
                    "contentType": "notice-boards", "endDate": "2026-12-30",
                    "attachments": [{"attIdtyfrId": "abc", "type": "application/pdf",
                                     "path": r"uploads\masterData\NoticeBoards\notice.pdf"}],
                }],
            })
        if path.endswith(".pdf"):
            return httpx.Response(
                200, content=self.pdf, headers={"Content-Type": "application/pdf"}
            )
        if "ibps.in" in request.url.host and path.startswith("/index.php"):
            return httpx.Response(200, text='<a href="/rural-bank-xv/">CRP rural bank</a>')
        return httpx.Response(
            200,
            text='<a href="/notice.pdf"><div class="detail-second-heading">Junior Engineer recruitment notification</div><div class="detail-first-heading">25 Sep 2026</div></a>',
        )

    def http_client(self, handler=None, resolver=None):
        return SafeHTTPClient(
            transport=httpx.MockTransport(handler or self.response),
            resolver=resolver
            or (
                lambda *args, **kwargs: [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
                ]
            ),
            pause=self.pause,
        )

    def source(self):
        return Source.objects.create(
            name="SSC",
            code="SSC",
            base_url="https://ssc.gov.in",
            notifications_url="https://ssc.gov.in/notices",
        )

    def item(self, **changes):
        return ScrapedItem(
            title="Junior Engineer recruitment",
            url="https://ssc.gov.in/notice.pdf",
            source_code="SSC",
            pdf_url="https://ssc.gov.in/notice.pdf",
            **changes,
        )


class SourceScraperTests(IngestionFixtures):
    def test_ssc_large_first_page_keeps_ingestion_bounded_and_monitor_offsets_consistent(self):
        from recruitment.management.commands import monitor_ssc

        requests = []

        def handler(request):
            response = self.response(request)
            if request.url.path.endswith("/robots.txt"):
                return response
            page = int(request.url.params["page"])
            requests.append((page, int(request.url.params["limit"])))
            payload = response.json()
            payload["paginate"] = {"currentPage": page, "totalRecords": 101, "totalPerpage": "100"}
            template = payload["data"][0]
            payload["data"] = [
                dict(template, id=str(i), attachments=[dict(
                    template["attachments"][0], attIdtyfrId=str(i),
                    path=f"uploads/masterData/NoticeBoards/job{i}.pdf",
                )]) for i in (range(100) if page == 1 else [100])
            ]
            return httpx.Response(200, json=payload)

        scraper = SCRAPERS["SSC"](client=self.http_client(handler))
        self.assertEqual(len(scraper.scrape()), 30)
        self.assertEqual(scraper.window, {"rows": 30, "total": 101})
        with patch.object(monitor_ssc, "BASELINE", "0"):
            report = monitor_ssc.scan(self.http_client(handler), None, full=True)
        self.assertEqual(report["summary"]["rows"], 101)
        self.assertEqual(requests, [(1, 15), (1, 15), (2, 100), (1, 100)])

    def test_board_rejects_overlaps_and_unbound_attachments(self):
        def handler(request):
            response = self.response(request)
            if request.url.path.endswith("/robots.txt"):
                return response
            payload = response.json()
            page = int(request.url.params["page"])
            self.assertEqual(request.url.params["limit"], "15")
            payload["paginate"] = {"currentPage": page, "totalRecords": 16, "totalPerpage": "15"}
            template = payload["data"][0]
            payload["data"] = [
                dict(template, id=str(i), attachments=[dict(
                    template["attachments"][0], attIdtyfrId=str(i) if i else "wrong",
                    path=f"uploads/masterData/NoticeBoards/job {i}.pdf",
                )]) for i in (range(15) if page == 1 else [1])
            ]
            return httpx.Response(200, json=payload)

        scraper = SCRAPERS["SSC"](client=self.http_client(handler))
        items = scraper.scrape()
        self.assertEqual(len(items), 14)
        self.assertTrue(items[0].url.endswith("job%201.pdf"))
        self.assertTrue(all(item.last_date is None for item in items))
        self.assertEqual(scraper.window, {"rows": 15, "total": 16})
        self.assertEqual(scraper.errors, ["ssc_invalid_attachment", "ssc_board_incomplete"])

    def test_each_source_discovers_notifications_and_pdf_links(self):
        from recruitment.core import REGISTRY

        for code, scraper_class in SCRAPERS.items():
            if code.startswith("AP_") or code in REGISTRY:
                continue  # Dedicated contracts in test_districts and test_core_feeds.
            with self.subTest(source=code):
                scraper = scraper_class(client=self.http_client())
                items = scraper.scrape()
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0].source_code, code)
                self.assertTrue(items[0].pdf_url.endswith("notice.pdf"))
                self.assertEqual(scraper.errors, [])
        self.assertTrue(
            all(
                request.headers["user-agent"].startswith("GovMatch-Ingestion-Bot")
                for request in self.requests
            )
        )

    def test_ibps_date_internal_crawl_and_deduplication(self):
        items = SCRAPERS["IBPS"](client=self.http_client()).scrape()
        self.assertEqual(items[0].published_on, date(2026, 9, 25))
        self.assertTrue(any(request.url.path == "/rural-bank-xv/" for request in self.requests))
        self.assertEqual(len(items), 1)

    def test_robots_disallow_stops_each_scraper(self):
        for scraper in SCRAPERS.values():
            client = self.http_client(
                lambda request: httpx.Response(200, text="User-agent: *\nDisallow: /")
            )
            instance = scraper(client=client)
            self.assertEqual(instance.scrape(), [])
            self.assertTrue(client.blocked)
            client.close()

    def test_source_failure_does_not_terminate_other_sources(self):
        def handler(request):
            if request.url.host == "ssc.gov.in":
                raise httpx.ConnectTimeout("private-token-secret")
            return self.response(request)

        results = run_ingestion(client_factory=lambda: self.http_client(handler))
        self.assertEqual(results[0]["status"], "blocked")
        self.assertTrue(all(result["status"] == "success" for result in results[1:]))
        self.assertEqual(Notification.objects.count(), 3)
        self.assertNotIn("private-token-secret", json.dumps(results))


class IngestionHTTPTests(IngestionFixtures):
    def test_decoded_gzip_response_can_be_read_without_decoding_again(self):
        import gzip

        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(200, stream=httpx.ByteStream(gzip.compress(b"listing")),
                                  headers={"Content-Encoding": "gzip"})

        with self.http_client(handler) as client:
            response = client.get("https://crda.ap.gov.in/listing")
            self.assertEqual(response.content, b"listing")
            self.assertNotIn("content-encoding", response.headers)
            self.assertEqual(response.headers["content-length"], "7")

    def test_https_official_domains_credentials_ports_and_public_dns(self):
        for url in (
            "http://ssc.gov.in/n",
            "https://evil.example/n",
            "https://ssc.gov.in.evil.example/n",
            "file:///etc/passwd",
            "https://user:secret@ssc.gov.in/n",
            "https://ssc.gov.in:8443/n",
        ):
            with self.subTest(url=url), self.assertRaises(IngestionError):
                canonical_url(url)
        self.assertEqual(canonical_url("https://SSC.gov.in/a#fragment"), "https://ssc.gov.in/a")
        with self.http_client(
            resolver=lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))]
        ) as client:
            with self.assertRaises(IngestionError):
                client.get("https://ssc.gov.in/n")
        self.assertEqual(self.requests, [])

    def test_temporary_dns_failure_retries_and_validates_the_new_answer(self):
        for address in ("8.8.8.8", "127.0.0.1"):
            resolver = Mock(side_effect=[socket.gaierror(socket.EAI_AGAIN, "temporary"),
                                         [(2, 1, 6, "", (address, 443))]])
            self.pause.reset_mock()
            with self.http_client(resolver=resolver) as client:
                if address == "127.0.0.1":
                    with self.assertRaisesRegex(IngestionError, "unsafe_address"):
                        client._public_host("ssc.gov.in")
                else:
                    client._public_host("ssc.gov.in")
            self.pause.assert_called_once_with(1)
            self.assertEqual(resolver.call_count, 2)
        self.assertEqual(self.requests, [])

    def test_dns_retries_are_bounded_and_skip_permanent_failures(self):
        for code, attempts in ((socket.EAI_AGAIN, 2), (socket.EAI_NONAME, 1)):
            resolver = Mock(side_effect=socket.gaierror(code, "offline"))
            with self.http_client(resolver=resolver) as client:
                with self.assertRaisesRegex(IngestionError, "dns_failed"):
                    client.get("https://ssc.gov.in/")
            self.assertEqual(resolver.call_count, attempts)
        self.assertEqual(self.requests, [])

    def test_redirect_cannot_escape_allowlist_or_https(self):
        for location in (
            "https://evil.example/token?secret=123",
            "http://ssc.gov.in/n",
            "https://127.0.0.1/n",
        ):

            def handler(request):
                if request.url.path == "/robots.txt":
                    return self.response(request)
                return httpx.Response(302, headers={"Location": location})

            with self.http_client(handler) as client, self.assertRaises(IngestionError):
                client.get("https://ssc.gov.in/start")
        self.assertFalse(any(request.url.host == "evil.example" for request in self.requests))

    def test_robots_checked_for_pdf_and_redirected_path(self):
        def handler(request):
            self.requests.append(request)
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /private")
            return httpx.Response(302, headers={"Location": "/private/notice.pdf"})

        with self.http_client(handler) as client, self.assertRaises(IngestionError):
            client.get("https://ssc.gov.in/start")
        self.assertFalse(any(request.url.path.startswith("/private") for request in self.requests))

    def test_robots_missing_allows_but_unavailable_fails_closed(self):
        for status, allowed in ((404, True), (403, False), (500, False)):
            with self.http_client(lambda request: httpx.Response(status)) as client:
                self.assertIs(client.robots_allowed("https://ssc.gov.in/n"), allowed)

    def test_retries_transient_failures_and_honors_retry_after(self):
        attempts = []

        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            attempts.append(1)
            return (
                httpx.Response(503, headers={"Retry-After": "3"})
                if len(attempts) == 1
                else httpx.Response(200, text="ok")
            )

        with self.http_client(handler) as client:
            self.assertEqual(client.get("https://ssc.gov.in/n").text, "ok")
            self.assertEqual(client.errors, [])
        self.pause.assert_any_call(3)
        self.assertEqual(len(attempts), 2)

    def test_retry_exhaustion_and_captcha_are_failures(self):
        for body, status in (
            ("blocked", 503),
            ("Please verify you are human", 200),
            ("g-recaptcha", 200),
            ("Login required", 401),
        ):
            with self.http_client(
                lambda request: (
                    httpx.Response(404)
                    if request.url.path == "/robots.txt"
                    else httpx.Response(status, text=body)
                )
            ) as client:
                with self.assertRaises(IngestionError):
                    client.get("https://ssc.gov.in/n")
                self.assertTrue(client.errors)

    def test_crawl_delay_and_size_limits(self):
        def handler(request):
            return httpx.Response(
                200,
                text="User-agent: *\nCrawl-delay: 2\nAllow: /"
                if request.url.path == "/robots.txt"
                else "x" * 50,
            )

        with self.http_client(handler) as client:
            self.assertEqual(client.get("https://ssc.gov.in/n").status_code, 200)
            self.assertTrue(self.pause.called)
            with self.assertRaises(IngestionError):
                client.get("https://ssc.gov.in/n", max_bytes=10)


class IngestionPDFExtractionTests(IngestionFixtures):
    def test_download_parse_text_and_page_cap(self):
        with self.http_client() as client:
            content = download_pdf(client, "https://ssc.gov.in/n.pdf")
        text = extract_text(content)
        self.assertIn("Junior Engineer", text)
        self.assertEqual(_extract_age_cutoff_date(text), date(2026, 8, 1))
        with pymupdf.open() as pdf:
            for index in range(26):
                pdf.new_page().insert_text((40, 40), f"Page marker {index}")
            text = extract_text(pdf.tobytes())
        self.assertIn("Page marker 24", text)
        self.assertIn("Page marker 25", text)

    def test_invalid_pdf_html_encryption_active_content_and_limits(self):
        for content in (b"<html>Login</html>", b"%PDF-fake"):
            with self.http_client(
                lambda request: (
                    httpx.Response(404)
                    if request.url.path == "/robots.txt"
                    else httpx.Response(200, content=content)
                )
            ) as client:
                with self.assertRaises(ValidationError):
                    download_pdf(client, "https://ssc.gov.in/n.pdf")
        with pymupdf.open(stream=self.pdf, filetype="pdf") as pdf:
            encrypted = pdf.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret"
            )
            pdf.embfile_add("payload.html", b"<script>bad</script>")
            active = pdf.tobytes()
        for content in (encrypted, active):
            with self.assertRaises(ValidationError):
                extract_text(content)
        with override_settings(INGESTION_MAX_TEXT=5), self.assertRaises(IngestionError):
            extract_text(self.pdf)

    def test_classifier_preserves_exclusions_and_corrigenda(self):
        for title, expected in (
            ("SSC Recruitment", "notification"),
            ("SSC results", "result"),
            ("Admit card", "admit_card"),
            ("Date extension corrigendum", "corrigendum"),
            ("Cancellation notice", "corrigendum"),
        ):
            self.assertEqual(classify_document_type(title), expected)

    def test_extraction_fields_and_original_behavior_parity(self):
        from app.ingestion.llm_extractor import extract_posts_fallback

        text = extract_text(self.pdf)
        migrated = [post.model_dump() for post in extract_posts(text)]
        original = [post.model_dump() for post in extract_posts_fallback(text)]
        self.assertEqual(migrated, original)
        self.assertTrue(any(post["age_max"] == 30 for post in migrated))
        self.assertEqual(extract_posts(""), [])
        self.assertNotEqual(
            _extract_degree("Candidates should be available; contact me"), "B.E./B.Tech"
        )
        self.assertIsNone(_extract_percentage("27% OBC reservation; 40% benchmark disability"))

    def test_multi_post_extraction_no_five_post_cap(self):
        text = "\n".join(f"Designation: Recruitment Officer {index}" for index in range(8))
        self.assertGreaterEqual(len(extract_posts(text)), 8)


class IngestionPersistenceTests(IngestionFixtures):
    def test_same_day_time_change_is_a_separate_snapshot(self):
        from datetime import time

        source = self.source()
        item = replace(self.item(), last_date=date(2027, 1, 1), closing_time=time(17))
        _, first = persist_item(source, item, self.pdf)
        changed = replace(item, closing_time=time(18))
        _, second = persist_item(source, changed, self.pdf)
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(second.closing_time, time(18))
        self.assertEqual(persist_item(source, changed, self.pdf)[0], "duplicate")

    def test_board_to_application_and_cancellation(self):
        from eligibility.services import evaluation_date
        from eligibility.tracking import track_post
        from notifications.models import Alert
        from notifications.services import process_recruitment_alerts

        user = User.objects.create_user(email="flow@example.invalid", password=None)
        profile = Profile.objects.create(
            user=user, dob=date(2000, 1, 1), category="General",
            degree="B.E.", branch="Computer Science", percentage=75,
        )
        self.client.force_login(user)
        url = reverse("eligibility:discover")
        run_ingestion(source="SSC", client_factory=self.http_client)
        notice = Notification.objects.get()
        post = notice.posts.get()
        self.assertContains(self.client.get(url), "No reviewed posts")
        self.assertIn("Computer Science", notice.raw_text)
        self.assertEqual(post.age_max, 30)
        # Simulate a reviewer checking the PDF and a separate official deadline.
        notice.last_date = evaluation_date()
        notice.save()
        post.required_degree = "B.E."
        post.qualification_text = "B.E."
        post.required_branch = "Computer Science"
        from eligibility.evaluator import OPTIONAL_REQUIREMENTS
        post.requirement_states = {
            name: "NO_RESTRICTION" for name in OPTIONAL_REQUIREMENTS if not getattr(post, name)
        }
        post.confidence = "high"
        post.needs_review = False
        post.save()
        publish_notification(notice.pk)
        response = self.client.get(url)
        self.assertEqual(response.context["counts"]["eligible"], 1)
        self.assertContains(response, notice.url)
        result = track_post(user, profile.pk, post.pk, "applied")
        Notification.objects.filter(pk=notice.pk).update(status="cancelled")
        self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 1)
        self.assertIn("cancelled", Alert.objects.get(user=user).message)
        self.assertContains(self.client.get(url), "No reviewed posts")
        result.refresh_from_db()
        self.assertEqual(result.result_status, "applied")
        self.assertEqual(result.verdict, "not_eligible")

    def test_all_sources_postgres_persistence_review_and_idempotency(self):
        self.assertEqual(connection.vendor, "postgresql")
        first = run_ingestion(client_factory=self.http_client)
        self.assertTrue(all(result["status"] == "success" for result in first))
        self.assertEqual(Source.objects.count(), 4)
        self.assertEqual(Notification.objects.count(), 4)
        self.assertTrue(Post.objects.exists())
        self.assertTrue(
            all(notification.posts.count() == 1 for notification in Notification.objects.all())
        )
        self.assertFalse(Post.objects.filter(needs_review=False).exists())
        second = run_ingestion(client_factory=self.http_client)
        self.assertEqual(Notification.objects.count(), 4)
        self.assertEqual(sum(result["duplicate"] for result in second), 4)
        self.assertEqual(IngestionRun.objects.count(), 8)
        self.assertTrue(
            all(
                source.last_checked and source.last_ingestion_status == "success"
                for source in Source.objects.all()
            )
        )
        self.assertEqual(len(list((self.root / "pdfs").glob("*.pdf"))), 4)

    def test_duplicate_titles_urls_and_changed_documents_are_snapshots(self):
        source = self.source()
        _, first = persist_item(source, self.item(), self.pdf)
        self.assertEqual(persist_item(source, self.item(), self.pdf)[0], "duplicate")
        self.assertEqual(
            persist_item(
                source, replace(self.item(), url="https://ssc.gov.in/alias.pdf"), self.pdf
            )[0],
            "duplicate",
        )
        content = document(
            "Corrigendum\nPost Name: Junior Engineer\nAge: 20 to 35 years.\nDegree: Graduation."
        )
        _, revision = persist_item(source, self.item(), content)
        self.assertIsNone(revision.supersedes_id)
        self.assertEqual(revision.review_state, "pending")
        self.assertNotEqual(first.content_hash, revision.content_hash)
        first.refresh_from_db()
        self.assertEqual(first.raw_text, extract_text(self.pdf))
        self.assertTrue((self.root / "pdfs" / first.pdf_path).is_file())
        self.assertTrue((self.root / "pdfs" / revision.pdf_path).is_file())

    def test_standalone_corrigendum_classification_and_missing_pdf(self):
        source = self.source()
        item = replace(
            self.item(),
            title="Corrigendum date extension",
            url="https://ssc.gov.in/update",
            pdf_url=None,
        )
        _, notification = persist_item(source, item, None)
        self.assertEqual(notification.status, "corrigendum")
        self.assertIsNone(notification.raw_text)
        self.assertIsNone(notification.pdf_path)
        self.assertTrue(notification.posts.get().needs_review)
        self.assertIsNone(notification.posts.get().required_degree)

    def test_dry_run_does_not_write_rows_pdfs_logs_or_timestamps(self):
        results = run_ingestion(source="SSC", dry_run=True, client_factory=self.http_client)
        self.assertEqual(results[0]["created"], 1)
        for model in (Source, Notification, Post, IngestionRun):
            self.assertEqual(model.objects.count(), 0)
        self.assertFalse((self.root / "pdfs").exists())
        self.assertFalse((self.root / "ingestion.log").exists())

    def test_source_enabled_settings_and_existing_alias(self):
        source = self.source()
        source.code = None
        source.enabled = False
        source.save()
        self.assertEqual(
            run_ingestion(source="SSC", client_factory=self.http_client)[0]["status"], "disabled"
        )
        self.assertEqual(self.requests, [])
        source.enabled = True
        source.save()
        run_ingestion(source="SSC", client_factory=self.http_client)
        self.assertEqual(Source.objects.count(), 1)
        source.refresh_from_db()
        self.assertEqual(source.code, "SSC")
        with (
            override_settings(INGESTION_ENABLED_SOURCES=["RRB"]),
            self.assertRaises(IngestionError),
        ):
            run_ingestion(source="SSC", client_factory=self.http_client)

    def test_validation_rolls_back_files_and_rows(self):
        source = self.source()
        with patch("recruitment.ingestion.persistence.Post.save", side_effect=RuntimeError("fail")):
            with self.assertRaises(RuntimeError):
                persist_item(source, self.item(), self.pdf)
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(Post.objects.exists())
        self.assertEqual(list((self.root / "pdfs").glob("*.pdf")), [])
        with self.assertRaises(ValidationError):
            persist_item(source, replace(self.item(), title="x" * 501), self.pdf)

    @override_settings(INGESTION_MAX_ITEMS=1)
    def test_empty_and_truncated_discovery_cannot_report_success(self):
        with patch.object(SCRAPERS["SSC"], "scrape", return_value=[]):
            empty = run_ingestion(source="SSC", client_factory=self.http_client)[0]
        self.assertEqual(empty["status"], "failed")
        self.assertIn("unverified_empty_listing", empty["error_codes"])
        with patch.object(SCRAPERS["SSC"], "scrape", return_value=[self.item()] * 2):
            limited = run_ingestion(source="SSC", client_factory=self.http_client)[0]
        self.assertEqual(limited["status"], "partial")
        self.assertIn("item_limit_reached", limited["error_codes"])
        output = io.StringIO()
        call_command("operations_status", stdout=output)
        inventory = json.loads(output.getvalue())["ingestion"]["by_source"]
        self.assertEqual(inventory["SSC"]["state"], "partial")
        self.assertEqual(inventory["IBPS"]["state"], "never_run")

    def test_invalid_item_is_isolated_and_result_documents_skipped(self):
        items = [
            replace(self.item(), url="https://evil.example/n.pdf"),
            replace(
                self.item(), title="SSC examination results", url="https://ssc.gov.in/results.pdf"
            ),
            self.item(),
        ]
        with patch.object(SCRAPERS["SSC"], "scrape", return_value=items):
            result = run_ingestion(source="SSC", client_factory=self.http_client)[0]
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(Notification.objects.count(), 1)

    def test_command_output_failure_exit_and_dry_run(self):
        output = io.StringIO()
        path = "recruitment.management.commands.run_ingestion.run_ingestion"
        with patch(
            path,
            side_effect=lambda **kwargs: run_ingestion(client_factory=self.http_client, **kwargs),
        ):
            call_command("run_ingestion", source="SSC", dry_run=True, stdout=output)
        self.assertTrue(json.loads(output.getvalue())["dry_run"])
        self.assertFalse(Source.objects.exists())
        with (
            patch(
                path,
                return_value=[
                    {"source": "SSC", "status": "failed", "error_codes": ["network_failed"]}
                ],
            ),
            self.assertRaises(CommandError),
        ):
            call_command("run_ingestion", source="SSC", stdout=io.StringIO())
        self.assertTrue((self.root / "ingestion.log").exists())

    def test_advisory_lock_blocks_overlapping_command(self):
        other = connection.copy(alias="ingestion_lock_test")
        try:
            with other.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", [LOCK_KEY])
            with self.assertRaisesMessage(IngestionError, "already_running"):
                run_ingestion(source="SSC", client_factory=self.http_client)
        finally:
            other.close()


class IngestionReviewTests(IngestionFixtures):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser(
            email="phase7-admin@example.com", password="Password123!"
        )
        self.candidate = User.objects.create_user(
            email="phase7-candidate@example.com", password="Password123!"
        )
        self.profile = Profile.objects.create(
            user=self.candidate, dob=date(2000, 1, 1), degree="Bachelor", category="General"
        )
        self.source_obj = self.source()
        _, self.notification = persist_item(self.source_obj, self.item(), self.pdf)
        self.post = self.notification.posts.first()

    def test_pending_records_hidden_from_public_and_evaluation(self):
        self.assertNotContains(self.client.get(reverse("foundation_home")), self.notification.title)
        for name, pk in (
            ("detail", self.notification.pk),
            ("pdf", self.notification.pk),
            ("post", self.post.pk),
        ):
            self.assertEqual(
                self.client.get(reverse(f"recruitment:{name}", args=[pk])).status_code, 404
            )
        self.assertNotContains(
            self.client.get(reverse("recruitment:list")), self.notification.title
        )
        self.assertEqual(self.client.get(reverse("recruitment:json")).json()["count"], 0)
        self.client.force_login(self.candidate)
        self.assertEqual(
            self.client.post(
                reverse("eligibility:evaluate", args=[self.post.pk]), {"profile": self.profile.pk}
            ).status_code,
            404,
        )
        from django.http import Http404

        with self.assertRaises(Http404):
            evaluate_for_user(self.candidate, self.profile.pk, self.post.pk)

    def test_admin_preview_edit_review_publish_and_public_visibility(self):
        self.client.force_login(self.admin)
        self.assertContains(
            self.client.get(
                reverse("admin:recruitment_notification_change", args=[self.notification.pk])
            ),
            "Approve and publish notification",
        )
        self.assertContains(self.client.get(reverse("recruitment:review")), self.notification.title)
        self.assertEqual(
            self.client.get(
                reverse("admin:recruitment_notification_change", args=[self.notification.pk])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("recruitment:detail", args=[self.notification.pk])).status_code,
            200,
        )
        review = reverse("recruitment:review_notification", args=[self.notification.pk])
        self.client.post(review, {
            "decision": "approve", "review_fingerprint": self.notification.review_fingerprint(),
        })
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.review_state, "pending")
        stale = self.notification.review_fingerprint()
        for post in self.notification.posts.all():
            action = reverse("recruitment:approve", args=[post.pk])
            self.client.post(action, {"review_fingerprint": "outdated"})
            post.refresh_from_db()
            self.assertTrue(post.needs_review)
            self.client.post(action, {"review_fingerprint": post.review_fingerprint()})
        self.client.post(review, {"decision": "approve", "review_fingerprint": stale})
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.review_state, "pending")
        self.client.post(review, {
            "decision": "approve", "review_fingerprint": self.notification.review_fingerprint(),
        })
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.review_state, "approved")
        self.client.logout()
        self.assertContains(self.client.get(reverse("recruitment:list")), self.notification.title)

    def test_reject_permissions_and_hidden_rejected_records(self):
        url = reverse("recruitment:review_notification", args=[self.notification.pk])
        self.assertEqual(self.client.post(url, {"decision": "reject"}).status_code, 302)
        self.client.force_login(self.candidate)
        self.assertEqual(self.client.post(url, {"decision": "reject"}).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(url, {
            "decision": "reject", "review_fingerprint": self.notification.review_fingerprint(),
        })
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.review_state, "rejected")
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse("recruitment:detail", args=[self.notification.pk])).status_code,
            404,
        )

    def test_edit_permission_does_not_grant_publication(self):
        editor = User.objects.create_user(
            email="editor@example.invalid", is_staff=True, role=User.Role.ADMIN,
        )
        editor.user_permissions.add(Permission.objects.get(
            codename="change_notification", content_type__app_label="recruitment",
        ))
        self.client.force_login(editor)
        response = self.client.post(
            reverse("recruitment:review_notification", args=[self.notification.pk]),
            {"decision": "approve", "review_fingerprint": self.notification.review_fingerprint()},
        )
        self.assertEqual(response.status_code, 403)

    def test_review_csrf_and_revision_relationship_validation(self):
        from django.test import Client

        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.admin)
        url = reverse("recruitment:review_notification", args=[self.notification.pk])
        self.assertEqual(protected.post(url, {"decision": "reject"}).status_code, 403)
        self.notification.supersedes = self.notification
        with self.assertRaises(ValidationError):
            self.notification.full_clean()

    def test_explicit_corrigendum_link_with_new_url_retires_original(self):
        self.notification.posts.update(needs_review=False, confidence="high")
        publish_notification(self.notification.pk)
        _, updated = persist_item(
            self.source_obj,
            replace(
                self.item(),
                title="Corrigendum notice",
                url="https://ssc.gov.in/new-corrigendum.pdf",
            ),
            document("Corrigendum\nPost Name: Engineer\nAge: 20 to 35 years."),
        )
        updated.supersedes = self.notification
        updated.full_clean()
        updated.save(update_fields=["supersedes"])
        updated.posts.update(needs_review=False, confidence="high")
        publish_notification(updated.pk)
        self.notification.refresh_from_db()
        self.assertFalse(self.notification.is_current)

    def test_approved_revision_retires_old_record_without_losing_evidence(self):
        self.notification.posts.update(needs_review=False, confidence="high")
        publish_notification(self.notification.pk)
        _, updated = persist_item(
            self.source_obj,
            self.item(),
            document(
                "Revised recruitment\nPost Name: Engineer\nAge: 20 to 35 years.\nGraduation required."
            ),
        )
        updated.posts.update(needs_review=False, confidence="high")
        publish_notification(updated.pk)
        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_current)
        updated.supersedes = self.notification
        updated.save(update_fields=["supersedes"])
        publish_notification(updated.pk)
        self.notification.refresh_from_db()
        self.assertFalse(self.notification.is_current)
        self.assertTrue(Notification.objects.filter(pk=self.notification.pk).exists())
        self.assertEqual(
            self.client.get(reverse("recruitment:detail", args=[self.notification.pk])).status_code,
            200,
        )
        self.assertEqual(self.client.get(reverse("recruitment:json")).json()["count"], 1)

    def test_ingestion_history_is_read_only_and_admin_only(self):
        run_ingestion(source="SSC", client_factory=self.client_http)
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse("admin:recruitment_ingestionrun_changelist")).status_code, 200
        )
        self.assertEqual(
            self.client.get(reverse("admin:recruitment_ingestionrun_add")).status_code, 403
        )
        self.client.force_login(self.candidate)
        self.assertEqual(
            self.client.get(reverse("admin:recruitment_ingestionrun_changelist")).status_code, 302
        )

    def client_http(self):
        return super().http_client()
