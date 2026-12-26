from dataclasses import replace
from datetime import date, time

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, override_settings

from recruitment.ingestion.apcrda import extract_contracts
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.persistence import persist_item
from recruitment.ingestion.runner import run_ingestion
from recruitment.ingestion.scrapers.apcrda import ContractItem
from recruitment.models import Notification, Post, Source
from recruitment.review import publish_notification
from recruitment.test_ingestion import IngestionFixtures, document


TECH = """EMPLOYMENT NOTIFICATION No.12/2026
APCRDA, Amaravati on contract basis
dt.08.12.2026 to dt.28.12.2026.
Upper Age
1 Technology Officer 01 Rs.2,00,000 - Rs.2,50,000 50 years
2 Junior Full Stack Engineer 02 Rs.50,000 - Rs.75,000 30 years
Total 3
Educational Qualification (common to all posts): Technical degree.
Selection Process: Interview
1. Technology Officer (01 Post)
1.1 Experience (Essential): At least 10 years including 3 leading a team.
1.2 Desirable: Research
2. Junior Full Stack Engineer (02 Posts)
2.1 Experience (Essential): At least 1 year in industry. Internships do not count.
2.2 Desirable: Portfolio."""

LEGAL = """APCRDA, Amaravati on contract basis
Two (02) Assistant Manager-Legal in the Legal Division
1 Assistant Manager- Legal 02 Bachelor's degree in Law from reputed Institutions.
Required experience in legal affairs and procurement are essential.
Infrastructure practice is desirable. Required to furnish year-wise cases with details.
A fixed monthly consolidated pay of Rs.61,960.00 will be offered.
Contract Tenure: One Year."""


class ContractParsingTests(SimpleTestCase):
    def test_multiple_roles_and_one_shared_qualification(self):
        first, second = extract_contracts(Notification(raw_text=TECH))
        self.assertEqual((first.vacancies, first.age_max), (1, 50))
        self.assertEqual((second.vacancies, second.age_max), (2, 30))
        self.assertEqual(first.qualification_text, second.qualification_text)
        self.assertEqual(first.pathways["routes"][0]["years"], 10)
        route = second.pathways["routes"][0]
        self.assertEqual(route["years"], 1)
        self.assertIn("Internships do not count", route["label"])
        self.assertNotIn("Portfolio", route["label"])

    def test_conflicting_rows_fail_closed(self):
        for text in (
            TECH.replace("Total 3", "Total 4"), TECH.replace("(02 Posts)", "(01 Post)"),
            TECH.replace("2.1 Experience", "1.1 Experience"), TECH.replace("2.2 Desirable", ""),
            LEGAL.replace("Two (02)", "Two (04)"), "Other format",
        ):
            with self.subTest(text=text), self.assertRaises(IngestionError):
                extract_contracts(Notification(raw_text=text))

    def test_tenure_is_not_an_experience_minimum(self):
        post, = extract_contracts(Notification(raw_text=LEGAL))
        self.assertNotIn("years", post.pathways["routes"][0])
        self.assertIsNone(post.age_max)
        self.assertIsNone(post.experience)
        self.assertEqual(post.vacancies, 2)


class ContractPersistenceTests(IngestionFixtures):
    @override_settings(INGESTION_ENABLED_SOURCES=["APCRDA"], DB_IS_LOCAL=True,
                       ENVIRONMENT="development")
    def test_archived_official_documents_through_candidate_discovery(self):
        from django.core.management.base import CommandError
        from eligibility.tracking import track_post
        from recruitment.management.commands.check_apcrda_december import fetch, review_local
        from datetime import datetime
        from pathlib import Path
        from unittest.mock import patch
        from zoneinfo import ZoneInfo

        import httpx
        from django.conf import settings
        from accounts.models import Profile, User
        from eligibility.models import EligibilityResult
        from notifications.services import process_recruitment_alerts

        root = Path(settings.BASE_DIR) / "research/r16/priority/local"
        listing = root / "scope-dec21-public/crda.ap.gov.in/crda"
        pdfs = root / "docs3/crda.ap.gov.in"
        if not listing.exists() or not pdfs.exists():
            self.skipTest("Local 21 December official APCRDA captures unavailable")
        captures = {
            "Careers_View.aspx": listing.read_bytes(),
            "91de08f8e465432e918084c5ede5e617.pdf": (pdfs / "crda-1").read_bytes(),
            "4f787ab342674eae9b03df612bdfef11.pdf": (pdfs / "crda-2").read_bytes(),
        }

        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(200, content=captures[request.url.path.split("/")[-1]])

        with patch("django.utils.timezone.now", return_value=datetime(
            2026, 12, 21, 12, tzinfo=ZoneInfo("Asia/Kolkata")
        )):
            result, = run_ingestion(client_factory=lambda: self.http_client(handler))
            self.assertEqual(result["created"], 2, result)
            user = User.objects.create_user(email="replay@example.invalid", password=None)
            profile = Profile.objects.create(user=user, dob=date(1998, 1, 1), category="General",
                                             degree="B.Tech", experience="2 years")
            self.client.force_login(user)
            url = "/dashboard/discover/"
            self.assertContains(self.client.get(url), "No reviewed posts")
            with self.http_client(handler) as client:
                evidence = fetch(client)
            review_local(evidence)
            self.assertEqual(Notification.objects.filter(review_state="pending").count(), 2)
            other = Notification.objects.get(title=evidence[-1][0].title).posts.first()
            original = other.salary
            other.salary = "Unverified"
            other.save()
            with self.assertRaises(CommandError):
                review_local(evidence, apply=True)
            self.assertEqual(Notification.objects.filter(review_state="pending").count(), 2)
            other.salary = original
            other.save()
            review_local(evidence, apply=True)
            self.assertEqual(sum(p.vacancies for n in Notification.objects.all()
                                 for p in n.posts.all()), 12)
            response = self.client.get(url)
            self.assertEqual(response.context["counts"], {"eligible": 0, "not_eligible": 0, "check": 8})
            self.assertContains(response, "Assistant Manager-Legal")
            self.assertContains(response, "Junior Full Stack Engineer")
            self.assertContains(response, "23:59 IST")
            self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 8)
            self.assertEqual(EligibilityResult.objects.filter(verdict="check").count(), 8)
            self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 0)
            profile.dob = date(1995, 2, 1)
            profile.work_history = [
                {"start": "2021-01-01", "end": None, "area": "frontend", "kind": "professional"}
            ]
            profile.save()
            filtered = self.client.get(url, {"profile": profile.pk, "service_only": "on"})
            self.assertEqual(filtered.context["counts"], {"eligible": 0, "check": 2, "not_eligible": 0})
            self.assertEqual({item["name"] for item in filtered.context["page_obj"]},
                             {"Junior Full Stack Engineer", "Front-End Engineer"})
            self.assertContains(filtered, "above the listed maximum of 30")
            self.assertContains(filtered, "official age cutoff is unknown")
            self.assertNotContains(filtered, "Senior Full Stack Engineer")
            self.assertContains(filtered, "React Native or Flutter")
            self.assertContains(filtered, "Immediate start onsite")
            self.assertNotContains(filtered, "Keycloak")
            junior = Notification.objects.get(title__endswith="12/2026").posts.get(
                post_name="Junior Full Stack Engineer")
            result = track_post(user, profile.pk, junior.pk, status="applied")
            self.assertEqual(result.result_status, "applied")
            self.assertEqual(junior.resources.get().notice_version,
                             junior.notification.review_fingerprint())
            self.assertContains(self.client.get(f"/applications/{result.pk}/"),
                                "section 6 for role requirements")
            from recruitment.preparation_plans import role_details, selection_plan
            from recruitment.preparation import current_resources
            from django.urls import reverse

            expected = {
                "Front-End Engineer": "React Native or Flutter",
                "Data Engineer": "Airflow or dbt",
                "AI/ML Engineer": "OpenCV and YOLO",
                "Senior Full Stack Engineer": "Python (FastAPI) or Java or Node.js",
                "Senior QA/QC Engineer": "Playwright, Selenium or Cypress",
            }
            for post in junior.notification.posts.all():
                page = self.client.get(reverse("recruitment:post", args=[post.pk]))
                self.assertContains(page, "Immediate start onsite")
                if post.post_name in expected:
                    self.assertContains(page, expected[post.post_name])
                else:
                    self.assertNotContains(page, "Listed skills")
                for other_name, skills in expected.items():
                    if post.post_name != other_name:
                        self.assertNotContains(page, skills)
            altered = Post.objects.get(pk=junior.pk)
            altered.notification.raw_text += " revised"
            self.assertIsNone(role_details(altered))

            response = self.client.get(f"/applications/{result.pk}/")
            self.assertContains(response, "Selection stages · 100 marks")
            self.assertContains(response, "section 6.3, page 4")
            self.assertContains(response, "Build a small form")
            self.assertNotContains(response, "document classifier")
            plans = [selection_plan(p, current_resources(p))
                     for p in junior.notification.posts.all()]
            self.assertEqual(len({plan["exercise"] for plan in plans}), 7)
            self.assertEqual([score for _, score in plans[0]["stages"]], [20, 30, 30, 20])
            legal = Notification.objects.get(title__endswith="13/2026").posts.get()
            legal_result = track_post(user, profile.pk, legal.pk, status="applied")
            legal_page = self.client.get(f"/applications/{legal_result.pk}/")
            self.assertContains(legal_page, "court case history by year")
            self.assertNotContains(legal_page, "Selection stages")
            junior.resources.update(section="Unreviewed")
            self.assertNotContains(self.client.get(f"/applications/{result.pk}/"),
                                   "Selection stages")

    @override_settings(INGESTION_ENABLED_SOURCES=["APCRDA"])
    def test_preview_compares_sibling_roles_without_publication(self):
        from accounts.models import User

        self.pdf = document(TECH)
        run_ingestion(source="APCRDA", client_factory=self.http_client)
        notice = Notification.objects.get()
        first = notice.posts.get(post_name="Technology Officer")
        reviewer = User.objects.create_superuser(email="reviewer@example.invalid", password=None)
        self.client.force_login(reviewer)
        response = self.client.post(f"/admin/review/{first.pk}/preview/", {
            "dob": "1994-02-27", "category": "general", "experience": "2 years",
        })
        self.assertContains(response, "Junior Full Stack Engineer")
        self.assertContains(response, "reported duration falls short")
        self.assertContains(response, "reported duration sufficient")
        self.assertContains(response, "Internships do not count")
        notice.refresh_from_db()
        self.assertEqual(notice.review_state, "pending")
        self.assertTrue(all(post.needs_review for post in notice.posts.all()))

    @override_settings(INGESTION_ENABLED_SOURCES=["APCRDA"])
    def test_listing_to_revision(self):
        self.pdf = document(TECH)
        result, = run_ingestion(source="APCRDA", client_factory=self.http_client)
        self.assertEqual(result["created"], 1, result)
        original = Notification.objects.get()
        self.assertEqual(original.posts.count(), 2)
        self.assertEqual(original.closing_time, time(23, 59))
        self.assertIsNone(original.published_on)
        self.assertIsNone(original.age_cutoff_date)
        self.assertEqual(original.review_state, "pending")
        original.posts.update(confidence="high", needs_review=False)
        publish_notification(original.pk)
        source = Source.objects.get()
        item = ContractItem(
            title=original.title, url=original.url, pdf_url=original.url, source_code="APCRDA",
            apply_url=original.apply_url, application_start=date(2026, 12, 8),
            last_date=original.last_date, closing_time=time(18),
        )
        _, revised = persist_item(source, item, self.pdf)
        self.assertEqual(revised.supersedes_id, original.pk)
        self.assertEqual(revised.review_state, "pending")
        self.assertEqual(persist_item(source, item, self.pdf)[0], "duplicate")
        with self.assertRaisesMessage(IngestionError, "apcrda_version_conflict"):
            persist_item(source, replace(item, closing_time=time(23, 59)), self.pdf)
        revised.posts.update(confidence="high", needs_review=False)
        publish_notification(revised.pk)
        original.refresh_from_db()
        self.assertFalse(original.is_current)
        with self.assertRaises(ValidationError):
            publish_notification(original.pk)

    @override_settings(INGESTION_ENABLED_SOURCES=["APCRDA"])
    def test_mismatch_is_reported_before_persistence(self):
        self.pdf = document(TECH.replace("28.12.2026", "29.12.2026"))
        result, = run_ingestion(source="APCRDA", client_factory=self.http_client)
        self.assertIn("apcrda_document_mismatch", result["error_codes"])
        self.assertFalse(Notification.objects.exists())
