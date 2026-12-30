"""Offline contracts. Every HTTP response here is a fixture, never a coverage claim."""
from datetime import date, timedelta
from hashlib import sha256
import json
from unittest.mock import patch

import httpx
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.utils import timezone

from accounts.models import Profile, User
from eligibility.tracking import track_post
from notifications.models import Alert
from notifications.services import process_recruitment_alerts
from recruitment.core import REGISTRY
from recruitment.ingestion import core_evidence as ev
from recruitment.ingestion.http import RobotsPolicy, USER_AGENT, canonical_url
from recruitment.ingestion.persistence import prepare_item
from recruitment.ingestion.runner import run_ingestion
from recruitment.ingestion.scrapers import SCRAPERS
from recruitment.ingestion.scrapers.base import ScrapedItem
from recruitment.models import IngestionRun, Notification, Post, Source
from recruitment.review import publish_notification
from recruitment.test_ingestion import IngestionFixtures, document


@override_settings(RECRUITMENT_SCOPE="core", INGESTION_ENABLED_SOURCES=list(REGISTRY))
class CoreTests(IngestionFixtures):
    def test_pdf_exclusion_with_end_anchor(self):
        policy = RobotsPolicy()
        policy.parse(["User-agent: *", "Disallow: /*.pdf$"])
        for path in ("a.pdf", "nested/b.pdf?dl=1", "nested/a%2Epdf"):
            self.assertFalse(policy.can_fetch(USER_AGENT, "https://bankofbaroda.bank.in/" + path))
        self.assertTrue(policy.can_fetch(USER_AGENT, "https://bankofbaroda.bank.in/careers"))

    def serve(self, request):
        path = request.url.path
        host = request.url.host
        if path == "/robots.txt" or path.endswith(".pdf") or host == "ssc.gov.in":
            return self.response(request)
        if host == "cms.upsc.gov.in":
            pdf = "https://www.upsc.gov.in/uploads/2026/12/"
            if path == "/exam-notification/":
                return httpx.Response(200, text='<table><tr><td>CDS</td><td>02/12/2026</td>'
                    '<td>11/04/2027</td><td>One Day</td><td>24/12/2026, 06:00 PM</td>'
                    '<td>Apply</td><td><button class="view-doc-btn" title="cds.pdf"></button>'
                    '</td></tr></table>')
            if path == "/advertisements/":
                data = {"advertisements": [{"advertisementNumber": "15 - 2026",
                    "displayTitle": "Advertisement 15/2026", "postingDate": "11/12/2026",
                    "pdfEnglishUrl": pdf + "AdvtNo-15-2026-Engl.pdf"}]}
                return httpx.Response(200, text="<script>" + json.dumps(data) + "</script>")
            if path == "/active-examinations/":
                return httpx.Response(200, text='<table><tr><td><a href="/active-examinations/cds/">CDS</a>'
                                      '</td><td>01/2027</td><td>Exam</td><td>24 Dec 2026, 06:00 PM</td></tr></table>')
            return httpx.Response(200, text='<script>{"notificationUrl":"' + pdf + 'cds.pdf"}</script>')
        if host == "portal-psc.ap.gov.in":
            name = "group" if path != "/" else "extension"
            return httpx.Response(200, text=f'<p>Extension of applications (Published on 11/12/2026)'
                f'<a href="https://psc.ap.gov.in/Documents/NotificationDocuments/{name}.pdf">'
                'Notification No.37/2026</a></p>')
        if host == "www.ibps.in":
            if path != "/" and not path.endswith("-xvi/"):
                cycle = str(request.url).replace("regional-rural-bank", "rural-bank").rstrip("/")
                return httpx.Response(200, text=f'<a href="{cycle}-xvi/">CRP</a>')
            return httpx.Response(200, text='<a href="/updates.pdf">Corrigendum</a>')
        if host == "rrb.indianrailways.gov.in":
            return httpx.Response(200, text='<a href="/getdata?cennum=01/2026&loc=bengaluru&category=Notification">Notification</a>')
        if host == "ner.indianrailways.gov.in":
            if "/view/" in path:
                return httpx.Response(200, text='<div>CEN 08/2024<span><a href="/offerings/vacancies/preview/548"></a></span></div>')
            return httpx.Response(200, text='<table><tr><td>1</td><td>Notification (CEN-08/2024)</td>'
                '<td>17.06.2026</td><td><a href="/a.pdf">Hindi</a><a href="/b.pdf">English</a></td></tr></table>')
        if host == "sbi.bank.in":
            return httpx.Response(200, text="<title>Request Rejected</title>")
        return httpx.Response(200, text="<p>Unknown layout</p>")

    def ingest(self, code=None, dry=False):
        return run_ingestion(source=code, dry_run=dry, client_factory=lambda: self.http_client(self.serve))

    def test_registry_and_partial_access(self):
        self.assertEqual({a.category for a in REGISTRY.values()},
                         {"UPSC", "SSC", "Railway", "Banking", "APPSC"})
        for code, feed in REGISTRY.items():
            self.assertEqual(SCRAPERS[code].notices_url, canonical_url(feed.listing))
            self.assertLessEqual(len(code), 16)
        reports = {r["source"]: r for r in self.ingest()}
        self.assertEqual(IngestionRun.objects.count(), len(REGISTRY))
        for code, n in {"SSC_BOARD": 1, "UPSC_FEED": 2, "APPSC": 2, "IBPS_CRP": 1, "RRC_NER": 1}.items():
            self.assertEqual(reports[code]["created"], n, reports[code])
            self.assertEqual(reports[code]["status"], "success")
        for code, reason in {"RRB_CEN": "railway_document_access_unverified",
                             "SBI": "access_control_detected", "BOB": "bank_listing_unverified"}.items():
            self.assertIn(reason, reports[code]["error_codes"])
            self.assertEqual(reports[code]["status"], "failed")
        self.assertFalse(Notification.objects.exclude(review_state="pending").exists())
        exam = Notification.objects.get(last_date__isnull=False)
        self.assertEqual((exam.last_date, exam.closing_time.hour), (date(2026, 12, 24), 18))
        self.assertIn("CDS", exam.title)
        self.assertFalse(Alert.objects.exists())
        self.assertEqual(self.ingest("APPSC", True)[0]["duplicate"], 2)
        self.assertEqual(IngestionRun.objects.count(), len(REGISTRY))

    def test_immutable_revision_and_unreviewed_criteria(self):
        self.ingest("SSC_BOARD")
        initial = Notification.objects.get()
        old = initial.content_hash
        draft = initial.posts.get()
        self.assertIn("Educational Qualification", draft.source_clause)
        self.assertTrue(draft.needs_review)
        self.assertEqual(initial.age_cutoff_date, date(2026, 8, 1))
        self.assertEqual(draft.source_page, 1)
        initial.posts.update(needs_review=False, confidence="high", source_page=None)
        with self.assertRaisesMessage(ValidationError, "individually evidenced"):
            publish_notification(initial.pk)
        initial.posts.update(post_name="Engineer", source_page=1, source_clause="Unsupported term")
        with self.assertRaisesMessage(ValidationError, "does not match its cited page"):
            publish_notification(initial.pk)
        initial.raw_text = "Unsupported term"
        initial.save(update_fields=["raw_text"])
        with self.assertRaisesMessage(ValidationError, "Stored page evidence differs"):
            publish_notification(initial.pk)
        self.assertEqual(self.ingest("SSC_BOARD")[0]["duplicate"], 1)
        original = self.pdf
        self.pdf = document("Revised vacancies. Age as on 01.12.2026. See Appendix.")
        self.ingest("SSC_BOARD")
        initial.refresh_from_db()
        child = initial.revisions.get()
        self.assertEqual(initial.content_hash, old)
        self.assertNotEqual(initial.pdf_path, child.pdf_path)
        self.assertEqual(child.status, "corrigendum")
        self.pdf = original
        self.assertIn("historical_version_returned", self.ingest("SSC_BOARD")[0]["error_codes"])

    def test_bank_detail_binding_ignores_display_dates_and_unrelated_pdf(self):
        target = REGISTRY["BOB"].listing + "/manager"
        def respond(request):
            if request.url.path == "/robots.txt":
                return self.response(request)
            if str(request.url) == target:
                return httpx.Response(200, text=(
                    '<a href="/India/Career/jobs.pdf">Detailed Advertisement</a>'
                    '<a href="/unrelated.pdf">AdvertIsEment</a>'))
            entry = {"prfile": "Manager", "cta": target, "lDate": "2026-12-27 23:30:00"}
            return httpx.Response(200, text="<script>var glblMasterCareerDetails = "
                                  + json.dumps([entry, entry]) + ";</script>")
        with self.http_client(respond) as client:
            feed = SCRAPERS["BOB"](client)
            item, = feed.scrape()
            self.assertEqual(item.pdf_url, "https://bankofbaroda.bank.in/India/Career/jobs.pdf")
            self.assertIsNone(item.last_date)
            self.assertEqual(feed.window["unique_details"], 1)
            self.assertFalse(feed.errors)

    def test_extension_links_exact_pair_without_publishing_or_overwriting(self):
        initial = self.pdf
        revised = document("Extension to 21 December")
        def responses(request):
            if request.url.path.endswith("/extension.pdf"):
                return httpx.Response(200, content=revised)
            return self.serve(request)
        counts = [6, 176, 10, 203, 7, 40, 29, 71, 5, 4, 90, 1, 47, 2, 3, 1, 1, 1, 1,
                  5, 3, 2, 3, 1, 1, 1, 2, 1, 2, 1]
        def rows(start, end):
            return " ".join(f"{n:02} Junior Officer {counts[n-1]:02}" + (
                f" {21 if n == 1 else 18}-{30 if n == 7 else 44} pay" if n <= 14 else ""
            ) for n in range(start, end+1))
        def clauses(start, end):
            return " ".join(f"{n:02} Must have a degree." + (
                " Certificate Course OR alternative." if n >= 11 else ""
            ) for n in range(start, end+1))
        pages = [rows(1, 13), rows(14, 30)+" Total 249 GRAND TOTAL 720", clauses(1, 1),
                 clauses(2, 11), clauses(12, 13)+" 14 to 30 Must hold degree. Note: If the applicant"]
        with patch.object(ev, "GROUP", sha256(initial).hexdigest()), patch.object(
            ev, "EXTENSION", sha256(revised).hexdigest()
        ), patch.object(ev, "read_pages", side_effect=[
            (pages, 5),
            (["Extension"], 1),
        ]):
            result, = run_ingestion(source="APPSC", client_factory=lambda: self.http_client(responses))
            self.assertEqual(result["created"], 2, result)
            parent = Notification.objects.get(supersedes=None)
            child = parent.revisions.get()
            self.assertEqual(parent.last_date, date(2026, 12, 11))
            self.assertEqual(child.last_date, date(2026, 12, 21))
            self.assertEqual(child.closing_time.hour, 23)
            self.assertEqual(result["documents"][1]["review_changes"]["last_date"],
                             ["2026-12-11", "2026-12-21"])
            roles = list(parent.posts.order_by("pk"))
            self.assertEqual([p.vacancies for p in roles], counts)
            self.assertEqual([p.age_min for p in roles[:2]], [21, 18])
            self.assertNotIn("03 Must", roles[1].qualification_text)
            self.assertEqual(roles[6].age_max, 30)
            self.assertEqual([len(p.pathways["routes"]) for p in roles[10:13]], [2, 2, 2])
            self.assertEqual(roles[-1].source_clause, "Must hold degree.")
            self.assertEqual(child.review_state, "pending")

    def test_untrusted_document_and_host_rejected(self):
        from recruitment.ingestion.http import IngestionError
        url = "https://other.gov.in/file.pdf"
        with self.assertRaises(IngestionError):
            prepare_item(ScrapedItem(title="Job", source_code="APPSC", url=url, pdf_url=url), self.pdf)
        with self.assertRaises(IngestionError):
            canonical_url("https://sbi.bank.in.example.org/file.pdf")

    def test_html_returned_as_robots_policy_stops_before_listing(self):
        requests = []
        def denied(request):
            requests.append(request.url.path)
            return httpx.Response(200, text="<html><title>Request Rejected</title></html>")
        report, = run_ingestion(source="RRB_CEN", client_factory=lambda: self.http_client(denied))
        self.assertEqual(requests, ["/robots.txt"])
        self.assertEqual(report["status"], "blocked")
        self.assertIn("robots_non_policy_response", report["error_codes"])
        self.assertFalse(Notification.objects.exists())

    def test_sbi_document_library_and_rrb_recovery(self):
        def response(request):
            if request.url.path == "/robots.txt" or request.url.path.endswith(".pdf"):
                return self.response(request)
            if request.url.path == "/getdata":
                return httpx.Response(200, text='CEN 01/2026 <a href="/notice.pdf">ALP</a>')
            if request.url.host == "sbi.bank.in":
                if request.url.path.startswith("/documents/"):
                    return httpx.Response(200, content=self.pdf)
                return httpx.Response(200, text='<a href="/documents/123/456/job.pdf/'
                    '30ed8874-9669-c1eb-17bd-e8e4dfe534bb?version=1.0">Advertisement</a>')
            return self.serve(request)
        for code in ["RRB_CEN", "SBI"]:
            report, = run_ingestion(source=code, client_factory=lambda: self.http_client(response))
            self.assertEqual(report["created"], 1, report)
            self.assertNotIn("version=1.0", json.dumps(report))
            self.assertNotIn("cennum=", json.dumps(report))

    def test_personalized_categories_and_tracking_continuity(self):
        user = User.objects.create_user(email="scope@example.invalid", password=None)
        self.client.force_login(user)
        profile = Profile.objects.create(user=user, dob=date(1998, 3, 2))
        def vacancy(code, label, host):
            source = Source.objects.create(name=label, code=code)
            notice = Notification.objects.create(source=source, title=label, review_state="approved",
                url=f"https://{host}/notice.pdf", last_date=timezone.localdate()+timedelta(days=5))
            return Post.objects.create(notification=notice, post_name=label, needs_review=False,
                                       confidence="high")
        other = vacancy("APCRDA", "Old application", "crda.ap.gov.in")
        result = track_post(user, profile.pk, other.pk, "applied")
        for code, feed in REGISTRY.items():
            vacancy(code, feed.label, feed.documents[0])
        page = self.client.get("/dashboard/discover/")
        self.assertNotContains(page, "Old application")
        self.assertEqual(page.context["counts"]["check"], 8)
        for name, count in (("UPSC", 1), ("SSC", 1), ("Banking", 3), ("Railway", 2), ("APPSC", 1)):
            page = self.client.get("/dashboard/discover/", {"profile": profile.pk, "category": name})
            self.assertEqual(page.context["counts"]["check"], count)
        self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 8)
        self.assertFalse(Alert.objects.filter(post=other).exists())
        result.refresh_from_db()
        self.assertEqual(result.result_status, "applied")
