from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile, User
from eligibility.models import EligibilityResult
from eligibility.services import evaluation_date
from eligibility.tracking import track_post
from recruitment.models import Notification, Post, PreparationResource
from recruitment.review import publish_notification


class DiscoveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="owner@example.com", password="TestPass123!")
        today = evaluation_date()
        cls.profile = Profile.objects.create(
            user=cls.user, dob=today - timedelta(days=9000), category="General", degree="B.Tech"
        )
        cls.notice = Notification.objects.create(
            title="Reviewed advert", url="https://ssc.gov.in/notice",
            age_cutoff_date=today, last_date=today, raw_text="Age 18 to 30."
        )
        cls.post = Post.objects.create(
            notification=cls.notice, post_name="Officer", age_min=18, age_max=30,
            required_degree="Bachelor", confidence="high", source_clause="Age 18 to 30."
        )
        cls.url = reverse("eligibility:discover")

    def setUp(self):
        self.client.force_login(self.user)

    def test_search_filters_before_pagination_and_preserves_selection(self):
        for i in range(17):
            Post.objects.create(notification=self.notice, post_name=f"Field officer {i}",
                                required_degree="Bachelor", age_min=18, age_max=30,
                                confidence="high", source_clause="Age 18 to 30.")
        publish_notification(self.notice.pk)
        query = dict(profile=self.profile.pk, q="Field Bachelor", deadline="0",
                     sort="deadline", verdict="eligible", tracking="new")
        response = self.client.get(self.url, query)
        self.assertContains(response, "q=Field+Bachelor")
        self.assertEqual(response.context["page_obj"].paginator.count, 17)
        self.assertEqual(len(self.client.get(self.url, query | {"page": 2}).context["page_obj"]), 2)
        for change in ({"deadline": "unknown"}, {"tracking": "saved"}, {"verdict": "not_eligible"}):
            self.assertContains(self.client.get(self.url, query | change), "No jobs match")
        self.assertEqual(self.client.get(self.url, {"sort": "invalid"}).status_code, 400)
        self.assertFalse(EligibilityResult.objects.exists())

    def test_discovery_uses_selected_profile_for_tracking_and_preparation(self):
        publish_notification(self.notice.pk)
        profile = Profile.objects.create(user=self.user, dob=self.profile.dob, degree="B.Tech",
                                         profile_name="Second", is_active=False)
        url = reverse("eligibility:track_post", args=[self.post.pk])
        response = self.client.get(url, {"profile": profile.pk})
        self.assertEqual(response.context["form"]["profile"].value(), profile.pk)
        self.assertFalse(EligibilityResult.objects.exists())
        saved = track_post(self.user, profile.pk, self.post.pk, "saved")
        filters = {"tracking": "saved", "profile": profile.pk}
        self.assertContains(self.client.get(self.url, filters), "Manage tracking")
        self.assertContains(self.client.get(self.url, filters | {"profile": self.profile.pk}), "No jobs match")
        path = reverse("eligibility:tracking", args=[saved.pk])
        self.assertRedirects(self.client.get(url, {"profile": profile.pk}), path)
        notes = "My notes\n[Done] Keep a copy of the submitted application"
        self.assertRedirects(self.client.post(path, {"status": "applied", "application_notes": notes}), path)
        self.assertContains(self.client.get(path), "My study plan")
        self.assertContains(self.client.get(self.url, filters | {"tracking": "applied"}), "Prepare for exam")
        saved.refresh_from_db()
        self.assertEqual(saved.application_notes, notes)
        other = User.objects.create_user(email="visitor@example.com", password="TestPass123!")
        foreign = Profile.objects.create(user=other, dob=profile.dob)
        self.assertEqual(self.client.get(url, {"profile": foreign.pk}).status_code, 404)

    def test_profile_guidance_and_live_deadline_alert(self):
        from notifications.models import Alert

        publish_notification(self.notice.pk)
        profile_page = self.client.get(reverse("accounts:profile"))
        self.assertContains(profile_page, 'href="#branch"')
        self.assertNotContains(profile_page, 'href="#degree"')
        self.assertContains(self.client.get(self.url), "Add to calendar")
        Alert.objects.create(user=self.user, type="deadline_reminder", notification=self.notice,
                             message="Check this deadline", deadline_on=evaluation_date() + timedelta(days=2))
        alerts = reverse("notifications:list")
        response = self.client.get(alerts, {"type": "deadline_reminder"})
        self.assertContains(response, "Current deadline")
        self.assertContains(response, "Add to calendar")
        self.assertNotContains(self.client.get(alerts, {"type": "preparation"}), "Check this deadline")
        Notification.objects.filter(pk=self.notice.pk).update(status="cancelled")
        self.assertNotContains(self.client.get(alerts), "Add to calendar")

    def test_service_filter_uses_one_route_and_preserves_profile_on_later_pages(self):
        self.profile.experience = "12 years"
        self.profile.save()
        routes = [
            {"label": "Support", "years": 3, "scope": {"area": "testing"}},
            {"label": "Build", "years": 2, "scope": {"area": "fullstack"}},
        ]
        for i in range(16):
            Post.objects.create(
                notification=self.notice, post_name=f"Engineer {i}", confidence="high",
                pathways={"routes": routes, "common": "A degree", "reference": "Page 2", "limits": {}},
            )
        publish_notification(self.notice.pk)
        filters = {"profile": self.profile.pk, "service_only": "on"}
        self.assertContains(self.client.get(self.url, filters), "clear the duration filter")
        self.profile.work_history = [
            dict(start="2021-01-01", end="2021-12-31", area="testing", kind="professional"),
            dict(start="2022-01-01", end="2022-12-31", area="fullstack", kind="professional"),
            dict(start="2023-01-01", end="2023-12-31", area="fullstack", kind="internship"),
        ]
        self.profile.save()
        self.assertContains(self.client.get(self.url, filters), "clear the duration filter")
        self.profile.work_history[-1]["kind"] = "professional"
        self.profile.save()
        response = self.client.get(self.url, filters)
        self.assertContains(response, "service_only=on")
        self.assertEqual(response.context["counts"], {"eligible": 0, "check": 16, "not_eligible": 0})
        page = self.client.get(self.url, filters | {"page": 2})
        self.assertEqual(len(page.context["page_obj"]), 1)
        self.assertContains(page, "listed duration for alternative 2")
        self.assertNotContains(page, "listed duration for alternative 1")
        self.assertEqual(self.client.get(self.url).context["counts"]["eligible"], 1)
        self.assertFalse(EligibilityResult.objects.exists())

    def test_late_page_keeps_verdict_order_and_only_verifies_displayed_clauses(self):
        from unittest.mock import patch
        from eligibility.evaluator import Evaluator

        for i in range(18):
            Post.objects.create(
                notification=self.notice, post_name=f"Match {i}", age_min=18, age_max=30,
                required_degree="Bachelor", confidence="high", source_clause="Age 18 to 30.",
            )
        Post.objects.create(notification=self.notice, post_name="Review", confidence="high")
        Post.objects.create(
            notification=self.notice, post_name="Too young", age_min=40, age_max=50,
            required_degree="Bachelor", confidence="high",
        )
        publish_notification(self.notice.pk)
        with patch.object(Evaluator, "_build_quoted_clause",
                          wraps=Evaluator._build_quoted_clause) as quote:
            response = self.client.get(self.url, {"page": 2})
        page = response.context["page_obj"]
        self.assertEqual(quote.call_count, 6)
        self.assertEqual(response.context["counts"], {"eligible": 19, "check": 1, "not_eligible": 1})
        self.assertEqual([r["name"] for r in page], [
            "Match 14", "Match 15", "Match 16", "Match 17", "Review", "Too young",
        ])
        self.assertContains(response, "Verbatim clause")
        Notification.objects.filter(pk=self.notice.pk).update(raw_text="Revised text")
        self.assertNotContains(self.client.get(self.url, {"page": 2}), "Verbatim clause")
        self.assertFalse(EligibilityResult.objects.exists())

    def test_review_to_application(self):
        self.assertContains(self.client.get(self.url), "No reviewed posts")
        publish_notification(self.notice.pk)
        response = self.client.get(self.url)
        self.assertContains(response, "Age 18 to 30.")
        self.assertEqual(response.context["counts"]["eligible"], 1)
        self.assertFalse(EligibilityResult.objects.exists())
        result = track_post(self.user, self.profile.pk, self.post.pk, status="applied")
        url = reverse("eligibility:tracking", args=[result.pk])
        self.post.refresh_from_db()
        resource = PreparationResource(
            post=self.post, kind="pattern", title="Written paper",
            url="https://ssc.gov.in/notice#page=4", section="Page 4",
        )
        resource.verify()
        resource.save()
        self.assertContains(self.client.get(url), "Written paper")
        Notification.objects.filter(pk=self.notice.pk).update(raw_text="Updated requirements")
        self.assertNotContains(self.client.get(url), "Written paper")
        resource.url = "https://example.com/fake"
        with self.assertRaises(ValidationError):
            resource.verify()

    def test_ownership_and_availability(self):
        other = User.objects.create_user(email="other@example.com", password="TestPass123!")
        foreign = Profile.objects.create(user=other, dob=self.profile.dob)
        self.assertEqual(self.client.get(self.url, {"profile": foreign.pk}).status_code, 400)
        publish_notification(self.notice.pk)
        query = Notification.objects.filter(pk=self.notice.pk)
        query.update(last_date=None)
        self.assertEqual(self.client.get(self.url).context["counts"]["check"], 1)
        for changes in [
            {"status": "cancelled"}, {"status": "error"}, {"is_current": False},
            {"last_date": evaluation_date() - timedelta(days=1)},
            {"published_on": evaluation_date() + timedelta(days=1)},
        ]:
            query.update(status="new", is_current=True, last_date=None)
            query.update(**changes)
            self.assertNotContains(self.client.get(self.url), "Officer")
