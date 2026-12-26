"""Phase 5 public, administrative, validation and PDF security regressions."""

import tempfile
import json
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pymupdf
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import Client, RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from recruitment import views
from recruitment.forms import NotificationAdminForm
from recruitment.models import Notification, Post, Source
from recruitment.validators import MAX_PDF_BYTES, validate_official_url


def pdf_bytes():
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), "Official recruitment notice")
        return document.tobytes()


class RecruitmentFixtures(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.source = Source.objects.create(
            name="SSC",
            base_url="https://ssc.gov.in",
            notifications_url="https://ssc.gov.in/notices",
        )
        cls.notification = Notification.objects.create(
            review_state="approved",
            source=cls.source,
            title="Graduate recruitment",
            url="https://ssc.gov.in/notice.pdf",
            apply_url="https://ssc.gov.in/apply",
            published_on=cls.today - timedelta(days=7),
            last_date=cls.today + timedelta(days=10),
        )
        cls.post = Post.objects.create(
            notification=cls.notification,
            post_name="Scientific Assistant",
            vacancies=0,
            age_min=0,
            age_max=30,
            min_percentage=0,
            needs_review=True,
            confidence="low",
            qualification_text="Bachelor of Science",
            source_clause="Age not above 30 years.",
            source_page=1,
        )
        cls.admin = User.objects.create_superuser(
            email="phase5-admin@example.com", password="TestPass123!"
        )
        cls.candidate = User.objects.create_user(
            email="phase5-user@example.com", password="TestPass123!"
        )
        cls.staff = User.objects.create_user(
            email="phase5-staff@example.com",
            password="TestPass123!",
            is_staff=True,
            role="admin",
        )

    def url(self, name, pk=None):
        return reverse(f"recruitment:{name}", args=[pk] if pk is not None else [])

    def ids(self, **params):
        response = self.client.get(self.url("list"), params)
        self.assertEqual(response.status_code, 200)
        return [obj.pk for obj in response.context["page_obj"]]

    def notification_data(self, **extra):
        return {
            "title": "Updated recruitment",
            "source": self.source.pk,
            "url": "https://ssc.gov.in/notice.pdf",
            "apply_url": "https://ssc.gov.in/apply",
            "status": "reviewed",
            "posts-TOTAL_FORMS": "0",
            "posts-INITIAL_FORMS": "0",
            "posts-MIN_NUM_FORMS": "0",
            "posts-MAX_NUM_FORMS": "1000",
            **extra,
        }


class PublicRecruitmentTests(RecruitmentFixtures):
    def test_listing_anonymous_and_candidate(self):
        for authenticated in (False, True):
            if authenticated:
                self.client.force_login(self.candidate)
            response = self.client.get(self.url("list"))
            self.assertContains(response, "Graduate recruitment")
            self.assertContains(response, "Scientific Assistant")
            self.assertContains(response, "SSC")
            self.assertNotContains(response, "+ Add Notification")
            self.assertNotContains(response, "My Verdict")

    def test_details_and_unknown_values_preserve_zero(self):
        response = self.client.get(self.url("detail", self.notification.pk))
        self.assertContains(response, self.url("post", self.post.pk))
        self.assertContains(response, "https://ssc.gov.in/apply")
        response = self.client.get(self.url("post", self.post.pk))
        for text in (
            "Bachelor of Science",
            "Age not above 30 years.",
            "Not specified",
            "verification",
            ">0<",
        ):
            self.assertContains(response, text)

    def test_empty_and_missing_records(self):
        self.assertContains(
            self.client.get(self.url("list"), {"q": "nonexistent"}),
            "No recruitment notifications found",
        )
        for route in ("detail", "post", "pdf"):
            self.assertEqual(self.client.get(self.url(route, 999999)).status_code, 404)
        self.post.delete()
        self.assertContains(
            self.client.get(self.url("detail", self.notification.pk)), "No vacancy details"
        )

    def test_search_title_post_name_case_insensitive_and_deduplicated(self):
        Post.objects.create(notification=self.notification, post_name="Scientific Officer")
        for term in ("GRADUATE", "scientific", "Assistant"):
            self.assertEqual(self.ids(q=term), [self.notification.pk])
        self.assertEqual(self.ids(q="no matching title"), [])

    def test_source_status_and_deadline_filters(self):
        another = Source.objects.create(
            name="IBPS", base_url="https://ibps.in", notifications_url="https://ibps.in"
        )
        reviewed = Notification.objects.create(
            review_state="approved",
            source=another,
            title="Clerks",
            url="https://ibps.in/notice",
            status="reviewed",
            last_date=self.today,
        )
        self.assertEqual(self.ids(source=self.source.pk), [self.notification.pk])
        self.assertEqual(self.ids(source=another.pk, status="reviewed"), [reviewed.pk])
        self.assertEqual(self.ids(status="corrigendum"), [])
        self.assertEqual(self.ids(deadline_from=self.today, deadline_to=self.today), [reviewed.pk])
        self.assertEqual(
            self.ids(q="Assistant", source=self.source.pk, status="new"), [self.notification.pk]
        )

    def test_invalid_filter_errors(self):
        for params in (
            {"source": 999999},
            {"source": "abc"},
            {"status": "bad"},
            {"sort": "-secret"},
            {"availability": "bad"},
            {"deadline_from": "yesterday"},
            {"deadline_from": "2026-12-31", "deadline_to": "2026-01-01"},
            {"q": "x" * 201},
        ):
            with self.subTest(params=params):
                response = self.client.get(self.url("list"), params)
                self.assertContains(response, "Correct the filters")
                self.assertEqual(list(response.context["page_obj"]), [])
                self.assertEqual(self.client.get(self.url("json"), params).status_code, 400)

    def test_sort_and_null_deadlines_last(self):
        no_date = Notification.objects.create(review_state="approved", title="A unknown", url="https://ssc.gov.in/a")
        soon = Notification.objects.create(
            review_state="approved",
            title="B soon",
            url="https://ssc.gov.in/b",
            last_date=self.today,
            published_on=self.today,
        )
        self.assertEqual(self.ids(sort="deadline"), [soon.pk, self.notification.pk, no_date.pk])
        self.assertEqual(
            self.ids(sort="deadline_desc"), [self.notification.pk, soon.pk, no_date.pk]
        )
        self.assertEqual(self.ids(sort="title"), [no_date.pk, soon.pk, self.notification.pk])
        self.assertEqual(self.ids(sort="published")[0], soon.pk)

    def test_pagination_stability_and_query_preservation(self):
        Notification.objects.bulk_create(
            [
                Notification(
                    review_state="approved",
                    title=f"Graduate batch {i}",
                    url="https://ssc.gov.in/n",
                    last_date=self.notification.last_date,
                )
                for i in range(25)
            ]
        )
        first = self.client.get(self.url("list"), {"q": "Graduate", "sort": "deadline", "page": 1})
        second = self.client.get(self.url("list"), {"q": "Graduate", "sort": "deadline", "page": 2})
        self.assertEqual(len(first.context["page_obj"]), 20)
        self.assertEqual(len(second.context["page_obj"]), 6)
        self.assertFalse(set(first.context["page_obj"]) & set(second.context["page_obj"]))
        self.assertContains(first, "q=Graduate&amp;sort=deadline&amp;page=2")
        self.assertEqual(len(self.ids(page="bad")), 20)
        self.assertEqual(len(self.ids(page=999)), 6)

    def test_expired_cancelled_error_today_and_unknown_deadline(self):
        for availability, status, deadline, label in (
            ("expired", "new", self.today - timedelta(days=1), "Expired"),
            ("closed", "cancelled", self.today + timedelta(days=5), "Closed"),
            ("unavailable", "error", self.today, "Unavailable"),
            ("open", "reviewed", self.today, "Open"),
            ("unknown", "corrigendum", None, "Deadline not specified"),
        ):
            with self.subTest(availability=availability):
                notification = Notification.objects.create(
                    review_state="approved",
                    title=label,
                    url="https://ssc.gov.in/n",
                    apply_url="https://ssc.gov.in/apply",
                    status=status,
                    last_date=deadline,
                )
                self.assertIn(notification.pk, self.ids(availability=availability))
                response = self.client.get(self.url("detail", notification.pk))
                self.assertContains(response, label)
                if availability in ("expired", "closed", "unavailable"):
                    self.assertNotContains(response, "https://ssc.gov.in/apply")
                self.assertEqual(notification.status, status)

    def test_deadline_uses_ist_date(self):
        with patch("django.utils.timezone.localdate", return_value=self.notification.last_date):
            self.assertEqual(self.notification.availability, "Open")
            self.assertIn(self.notification.pk, self.ids(availability="open"))
        with patch(
            "django.utils.timezone.localdate",
            return_value=self.notification.last_date + timedelta(days=1),
        ):
            self.assertEqual(self.notification.availability, "Expired")

    def test_deleted_and_null_source(self):
        self.source.delete()
        self.notification.refresh_from_db()
        self.assertIsNone(self.notification.source_id)
        for route, pk in (("list", None), ("detail", self.notification.pk), ("post", self.post.pk)):
            self.assertContains(self.client.get(self.url(route, pk)), "Source unavailable")

    def test_legacy_unsafe_links_hidden_and_html_escaped(self):
        Notification.objects.filter(pk=self.notification.pk).update(
            title='<script>alert("bad")</script>',
            url="javascript:alert(1)",
            apply_url="https://evil.example/apply",
            pdf_path="private-path-secret.pdf",
            raw_text="internal-raw-secret",
        )
        for route in ("list", "detail", "json"):
            response = self.client.get(
                self.url(route, self.notification.pk if route == "detail" else None)
            )
            self.assertNotContains(response, "javascript:")
            self.assertNotContains(response, "evil.example")
            self.assertNotContains(response, "private-path-secret")
            self.assertNotContains(response, "internal-raw-secret")
        self.assertContains(
            self.client.get(self.url("detail", self.notification.pk)), "&lt;script&gt;"
        )

    def test_json_paginated_and_explicit_fields(self):
        response = self.client.get(self.url("json"), {"q": "Assistant"})
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["posts"][0]["vacancies"], 0)
        self.assertNotIn("raw_text", data["results"][0])
        self.assertNotIn("pdf_path", data["results"][0])

    def test_query_efficiency(self):
        for index in range(10):
            notification = Notification.objects.create(
                review_state="approved",
                title=f"Batch {index}", source=self.source, url="https://ssc.gov.in/n"
            )
            Post.objects.bulk_create(
                [Post(notification=notification, post_name=f"Post {i}") for i in range(3)]
            )
        with self.assertNumQueries(4):
            self.client.get(self.url("list"))
        with self.assertNumQueries(2):
            self.client.get(self.url("detail", self.notification.pk))
        with self.assertNumQueries(1):
            self.client.get(self.url("post", self.post.pk))
        with self.assertNumQueries(3):
            self.client.get(self.url("json"))

    def test_public_routes_reject_mutations(self):
        for name, pk in (
            ("list", None),
            ("json", None),
            ("detail", self.notification.pk),
            ("post", self.post.pk),
            ("pdf", self.notification.pk),
        ):
            for method in ("post", "put", "patch", "delete"):
                self.assertEqual(
                    getattr(self.client, method)(
                        self.url(name, pk), {"title": "hacked"}
                    ).status_code,
                    405,
                )
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.title, "Graduate recruitment")


class RecruitmentValidationTests(RecruitmentFixtures):
    def test_official_url_policy(self):
        for url in (
            "https://ssc.gov.in/n",
            "http://www.upsc.gov.in/n",
            "https://agency.nic.in/n",
            "https://ibps.in",
            "https://ibpsonline.ibps.in/apply",
        ):
            validate_official_url(url)
        for url in (
            "javascript:alert(1)",
            "data:application/pdf,a",
            "file:///etc/passwd",
            "ftp://ssc.gov.in/n",
            "https://ssc.gov.in.evil.example/n",
            "https://evilgov.in/n",
            "https://evil.example/n",
            "https://ssc.gov.in@evil.example/n",
            "https://user:pass@ssc.gov.in/n",
            "https://127.0.0.1/n",
            "https://ssc.gov.in:9000/n",
            "https://ssc.gov.in/\nfile",
            "https://ssc.gov.in\\evil/n",
        ):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                validate_official_url(url)

    def test_model_validation_urls_and_dates(self):
        for field in ("base_url", "notifications_url"):
            setattr(self.source, field, "https://evil.example")
            with self.assertRaises(ValidationError):
                self.source.full_clean()
            self.source.refresh_from_db()
        for field in ("url", "apply_url"):
            setattr(self.notification, field, "https://evil.example")
            with self.assertRaises(ValidationError):
                self.notification.full_clean()
            self.notification.refresh_from_db()
        self.notification.last_date = self.notification.published_on - timedelta(days=1)
        with self.assertRaises(ValidationError):
            self.notification.full_clean()

    def test_post_validation(self):
        for field, value in (
            ("vacancies", -1),
            ("age_min", -1),
            ("age_max", -1),
            ("age_min", 31),
            ("min_percentage", -1),
            ("min_percentage", 101),
            ("min_percentage", float("nan")),
            ("source_page", 0),
        ):
            with self.subTest(field=field, value=value):
                setattr(self.post, field, value)
                with self.assertRaises(ValidationError):
                    self.post.full_clean()
                self.post.refresh_from_db()
        self.post.full_clean()


class RecruitmentPDFTests(RecruitmentFixtures):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.override = override_settings(RECRUITMENT_PDF_ROOT=Path(self.temp.name))
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.content = pdf_bytes()
        Path(self.temp.name, "valid.pdf").write_bytes(self.content)
        self.notification.pdf_path = "valid.pdf"
        self.notification.save(update_fields=["pdf_path"])

    def test_private_file_inventory_reports_missing_and_unreferenced_without_writes(self):
        missing = Notification.objects.create(
            title="Missing fixture", url="https://ssc.gov.in/missing", pdf_path="missing.pdf",
        )
        invalid = Notification.objects.create(
            title="Invalid fixture", url="https://ssc.gov.in/invalid", pdf_path="../invalid.pdf",
        )
        orphan = Path(self.temp.name, "unreferenced.pdf")
        orphan.write_bytes(self.content)
        output = StringIO()
        call_command("audit_recruitment_files", stdout=output)
        result = json.loads(output.getvalue())
        self.assertEqual(result["referenced_pdf_files"], 1)
        self.assertEqual(result["unreferenced_pdf_files"], 1)
        self.assertEqual(result["missing_notification_ids"], [missing.pk])
        self.assertEqual(result["invalid_notification_ids"], [invalid.pk])
        self.assertEqual(orphan.read_bytes(), self.content)
        self.assertNotIn(self.temp.name, output.getvalue())

    def test_pdf_download_view_headers_and_content(self):
        for params, disposition in (({}, "attachment"), ({"view": "1"}, "inline")):
            response = self.client.get(self.url("pdf", self.notification.pk), params)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertIn(disposition, response["Content-Disposition"])
            self.assertIn(
                f"notification-{self.notification.pk}.pdf", response["Content-Disposition"]
            )
            self.assertNotIn("valid.pdf", response["Content-Disposition"])
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
            self.assertIn("default-src 'none'", response["Content-Security-Policy"])
            self.assertEqual(b"".join(response.streaming_content), self.content)

    def test_paths_missing_invalid_and_traversal_rejected(self):
        Path(self.temp.name, "html.pdf").write_bytes(b"<script>bad</script>")
        Path(self.temp.name, "fake.pdf").write_bytes(b"%PDF-1.4 not a document")
        for path in (
            None,
            "missing.pdf",
            "../outside.pdf",
            "nested/../../outside.pdf",
            str(Path(self.temp.name, "valid.pdf")),
            "html.pdf",
            "fake.pdf",
            ".env",
            "https://ssc.gov.in/n.pdf",
        ):
            with self.subTest(path=path):
                Notification.objects.filter(pk=self.notification.pk).update(pdf_path=path)
                response = self.client.get(self.url("pdf", self.notification.pk))
                self.assertEqual(response.status_code, 404)
                self.assertNotContains(response, self.temp.name, status_code=404)

    def test_symlink_escape_rejected_if_supported(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside, "outside.pdf")
            target.write_bytes(self.content)
            try:
                Path(self.temp.name, "link.pdf").symlink_to(target)
            except OSError:
                self.skipTest("Windows symlink privilege unavailable")
            Notification.objects.filter(pk=self.notification.pk).update(pdf_path="link.pdf")
            self.assertEqual(
                self.client.get(self.url("pdf", self.notification.pk)).status_code, 404
            )

    def test_upload_validation_size_type_structure_and_encryption(self):
        encrypted = None
        with pymupdf.open(stream=self.content, filetype="pdf") as document:
            encrypted = document.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret"
            )
        for name, content in (
            ("bad.html", self.content),
            ("bad.pdf", b"<html>bad"),
            ("fake.pdf", b"%PDF-not-valid"),
            ("encrypted.pdf", encrypted),
        ):
            form = NotificationAdminForm(
                files={"pdf_upload": SimpleUploadedFile(name, content)},
                data=self.notification_data(),
            )
            self.assertFalse(form.is_valid())
            self.assertIn("pdf_upload", form.errors)
        upload = SimpleUploadedFile("large.pdf", self.content)
        upload.size = MAX_PDF_BYTES + 1
        form = NotificationAdminForm(files={"pdf_upload": upload}, data=self.notification_data())
        self.assertFalse(form.is_valid())
        self.assertIn("pdf_upload", form.errors)

    def test_pdf_active_content_and_embedded_attachments_rejected(self):
        for attachment in (False, True):
            with pymupdf.open(stream=self.content, filetype="pdf") as document:
                if attachment:
                    document.embfile_add("payload.html", b"<script>alert(1)</script>")
                else:
                    action = document.get_new_xref()
                    document.update_object(action, "<< /S /JavaScript /JS (app.alert(1)) >>")
                    document.xref_set_key(document.pdf_catalog(), "OpenAction", f"{action} 0 R")
                content = document.tobytes(deflate=True)
            form = NotificationAdminForm(
                files={"pdf_upload": SimpleUploadedFile("active.pdf", content)},
                data=self.notification_data(),
            )
            self.assertFalse(form.is_valid())
            self.assertIn("pdf_upload", form.errors)
            Path(self.temp.name, "active.pdf").write_bytes(content)
            Notification.objects.filter(pk=self.notification.pk).update(pdf_path="active.pdf")
            self.assertEqual(
                self.client.get(self.url("pdf", self.notification.pk)).status_code, 404
            )

    def test_admin_upload_and_private_storage(self):
        self.client.force_login(self.admin)
        data = self.notification_data(
            pdf_upload=SimpleUploadedFile(
                "../../notice.pdf", self.content, content_type="application/pdf"
            )
        )
        response = self.client.post(reverse("admin:recruitment_notification_add"), data)
        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(title="Updated recruitment")
        self.assertTrue(Path(self.temp.name, notification.pdf_path).is_file())
        self.assertNotIn("notice", notification.pdf_path)
        response = self.client.get(self.url("pdf", notification.pk))
        self.assertEqual(b"".join(response.streaming_content), self.content)


class RecruitmentAdminTests(RecruitmentFixtures):
    def test_anonymous_candidate_role_and_permissions(self):
        self.assertEqual(self.client.get(self.url("review")).status_code, 302)
        self.assertEqual(self.client.get(self.url("add")).status_code, 302)
        for user in (self.candidate, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url("review")).status_code, 403)
            self.assertEqual(self.client.post(self.url("approve", self.post.pk)).status_code, 403)
            self.assertEqual(self.client.get(self.url("add")).status_code, 403)
        # Even Django permissions cannot grant a candidate role recruitment access.
        self.candidate.is_staff = True
        self.candidate.save()
        self.candidate.user_permissions.set(
            Permission.objects.filter(content_type__app_label="recruitment")
        )
        self.client.force_login(self.candidate)
        self.assertEqual(self.client.get(self.url("review")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("admin:recruitment_post_changelist")).status_code, 403
        )

    def test_admin_lists_search_filters_and_relationship_navigation(self):
        self.client.force_login(self.admin)
        Post.objects.create(notification=self.notification, post_name="Scientific Officer")
        for model in ("source", "notification", "post"):
            response = self.client.get(reverse(f"admin:recruitment_{model}_changelist"))
            self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse("admin:recruitment_notification_changelist"), {"q": "Scientific"}
        )
        self.assertContains(response, "Graduate recruitment")
        self.assertEqual(response.context["cl"].result_count, 1)
        self.assertEqual(list(response.context["cl"].result_list)[0].post_count, 2)
        self.assertContains(response, reverse("admin:recruitment_post_changelist"))
        for params, present in (
            ({"status__exact": "reviewed"}, False),
            ({"source__id__exact": self.source.pk}, True),
        ):
            response = self.client.get(reverse("admin:recruitment_notification_changelist"), params)
            self.assertEqual(response.context["cl"].result_count, int(present))
        response = self.client.get(
            reverse("admin:recruitment_post_changelist"), {"review": "pending", "q": "Assistant"}
        )
        self.assertEqual(response.context["cl"].result_count, 1)
        self.assertContains(
            response, reverse("admin:recruitment_notification_change", args=[self.notification.pk])
        )
        response = self.client.get(
            reverse("admin:recruitment_source_changelist"), {"q": "SSC", "robots_ok__exact": "1"}
        )
        self.assertEqual(response.context["cl"].result_count, 1)

    def test_candidate_cannot_create_edit_or_delete_any_recruitment_model(self):
        self.candidate.is_staff = True
        self.candidate.save()
        self.candidate.user_permissions.set(
            Permission.objects.filter(content_type__app_label="recruitment")
        )
        self.client.force_login(self.candidate)
        for model, obj in (
            ("source", self.source),
            ("notification", self.notification),
            ("post", self.post),
        ):
            for action in ("add", "change", "delete"):
                args = [] if action == "add" else [obj.pk]
                response = self.client.post(
                    reverse(f"admin:recruitment_{model}_{action}", args=args),
                    {"post": "yes", "title": "hacked"},
                )
                self.assertEqual(response.status_code, 403)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.title, "Graduate recruitment")
        self.assertEqual(Source.objects.count(), 1)
        self.assertEqual(Post.objects.count(), 1)

    def test_admin_create_notification_with_inline_and_edit_post(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("admin:recruitment_notification_add"),
            self.notification_data(
                **{
                    "posts-TOTAL_FORMS": "1",
                    "posts-0-post_name": "New Officer",
                    "posts-0-vacancies": "42",
                    "posts-0-confidence": "medium",
                }
            ),
        )
        self.assertEqual(response.status_code, 302)
        notification = Notification.objects.get(title="Updated recruitment")
        self.assertEqual(notification.posts.get().vacancies, 42)
        self.assertEqual(notification.review_state, Notification.ReviewState.PENDING)
        self.assertTrue(notification.posts.get().needs_review)
        response = self.client.post(
            reverse("admin:recruitment_post_change", args=[self.post.pk]),
            {
                "notification": self.notification.pk,
                "post_name": "Updated Assistant",
                "age_min": "18",
                "age_max": "30",
                "confidence": "high",
                "vacancies": "3",
                "criteria_hash": "forged",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.post_name, "Updated Assistant")
        self.assertIsNone(self.post.criteria_hash)
        self.assertTrue(self.post.needs_review)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.review_state, Notification.ReviewState.PENDING)

    def test_admin_invalid_edits_and_readonly_fields(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("admin:recruitment_notification_change", args=[self.notification.pk]),
            self.notification_data(
                url="javascript:bad",
                ingested_by="scraper",
                pdf_path="../secrets.pdf",
                last_verified="2026-01-01",
                **{
                    "posts-INITIAL_FORMS": "1",
                    "posts-TOTAL_FORMS": "1",
                    "posts-0-id": self.post.pk,
                    "posts-0-notification": self.notification.pk,
                    "posts-0-post_name": self.post.post_name,
                },
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.errors)
        self.notification.refresh_from_db()
        self.assertEqual(self.notification.ingested_by, "manual")
        self.assertIsNone(self.notification.pdf_path)
        response = self.client.post(
            reverse("admin:recruitment_post_change", args=[self.post.pk]),
            {
                "notification": self.notification.pk,
                "post_name": "Invalid",
                "age_min": 40,
                "age_max": 20,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("age_max", response.context["adminform"].form.errors)

    def test_admin_source_create_validation_and_delete_preserves_notification(self):
        self.client.force_login(self.admin)
        url = reverse("admin:recruitment_source_add")
        response = self.client.post(
            url,
            {
                "name": "Bad",
                "base_url": "https://evil.example",
                "notifications_url": "https://ssc.gov.in/n",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Source.objects.filter(name="Bad").exists())
        response = self.client.post(
            url,
            {
                "name": "TNPSC",
                "base_url": "https://tnpsc.gov.in",
                "notifications_url": "https://tnpsc.gov.in/n",
                "robots_ok": "on",
            },
        )
        self.assertEqual(response.status_code, 302)
        response = self.client.post(
            reverse("admin:recruitment_source_delete", args=[self.source.pk]), {"post": "yes"}
        )
        self.assertEqual(response.status_code, 302)
        self.notification.refresh_from_db()
        self.assertIsNone(self.notification.source_id)

    def test_review_queue_rule_approval_and_audit(self):
        self.client.force_login(self.admin)
        flagged = Post.objects.create(
            notification=self.notification,
            post_name="Flagged",
            needs_review=True,
            confidence="high",
        )
        low = Post.objects.create(notification=self.notification, post_name="Low", confidence="low")
        unknown = Post.objects.create(notification=self.notification, post_name="Unknown")
        Post.objects.create(
            notification=self.notification, post_name="Already verified", confidence="high"
        )
        response = self.client.get(self.url("review"))
        self.assertEqual(set(response.context["page_obj"]), {self.post, flagged, low, unknown})
        self.assertEqual(self.client.get(self.url("approve", self.post.pk)).status_code, 405)
        response = self.client.post(self.url("approve", self.post.pk), {
            "review_fingerprint": Post.objects.get(pk=self.post.pk).review_fingerprint(),
        }, follow=True)
        self.assertContains(response, "Post criteria approved.")
        self.post.refresh_from_db()
        self.assertEqual(self.post.confidence, "high")
        self.assertFalse(self.post.needs_review)
        self.assertTrue(
            LogEntry.objects.filter(user=self.admin, object_id=str(self.post.pk)).exists()
        )
        self.assertEqual(self.client.post(self.url("approve", 999999)).status_code, 404)

    def test_review_does_not_bypass_model_validation(self):
        self.client.force_login(self.admin)
        for model, pk, update in (
            (Post, self.post.pk, {"age_max": -1}),
            (Notification, self.notification.pk, {"url": "https://evil.example/n"}),
        ):
            model.objects.filter(pk=pk).update(**update)
            response = self.client.post(self.url("approve", self.post.pk), {
                "review_fingerprint": Post.objects.get(pk=self.post.pk).review_fingerprint(),
            }, follow=True)
            self.assertContains(response, "Approval blocked")
            self.post.refresh_from_db()
            self.assertTrue(self.post.needs_review)
            Post.objects.filter(pk=self.post.pk).update(age_max=30)

    def test_review_view_only_permissions_and_unverified_admin(self):
        self.staff.user_permissions.add(
            Permission.objects.get(codename="view_post", content_type__app_label="recruitment")
        )
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url("review")).status_code, 200)
        self.assertEqual(self.client.post(self.url("approve", self.post.pk)).status_code, 403)
        self.assertEqual(
            self.client.get(
                reverse("admin:recruitment_post_change", args=[self.post.pk])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("admin:recruitment_post_change", args=[self.post.pk]),
                {"post_name": "hacked"},
            ).status_code,
            403,
        )
        self.admin.is_verified = False
        self.admin.save()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url("review")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("admin:recruitment_notification_changelist")).status_code, 403
        )

    def test_csrf_protection_review_and_admin(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(self.url("approve", self.post.pk)).status_code, 403)
        self.assertEqual(client.post(reverse("admin:recruitment_source_add"), {}).status_code, 403)
        client.get(self.url("review"))
        token = client.cookies["csrftoken"].value
        response = client.post(self.url("approve", self.post.pk), HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 302)

    def test_review_query_count_is_constant(self):
        Post.objects.bulk_create(
            [
                Post(notification=self.notification, post_name=f"Review {i}", needs_review=True)
                for i in range(10)
            ]
        )
        request = RequestFactory().get(self.url("review"))
        request.user = self.admin
        request.session = {}
        with CaptureQueriesContext(connection) as queries:
            response = views.review_queue(request)
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(queries), 3)

    def test_pending_notice_pages_include_all_drafts(self):
        self.client.force_login(self.admin)
        notices = Notification.objects.bulk_create([
            Notification(title=f"Review item {number}", url=f"https://ssc.gov.in/{number}")
            for number in range(24)
        ])
        first = self.client.get(self.url("review"))
        second = self.client.get(self.url("review"), {"notice_page": 2})
        self.assertContains(first, "Next notices")
        first_ids = {item.pk for item in first.context["pending_notifications"]}
        second_ids = {item.pk for item in second.context["pending_notifications"]}
        self.assertEqual(len(first_ids), 20)
        self.assertFalse(first_ids & second_ids)
        self.assertEqual(first_ids | second_ids, {notice.pk for notice in notices})
