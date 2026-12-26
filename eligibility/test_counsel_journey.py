from datetime import datetime
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import TestCase

from accounts.models import Profile, User
from eligibility.services import evaluate_for_user, result_is_stale
from notifications.services import process_recruitment_alerts
from recruitment.models import Post, Source
from recruitment.review import publish_notification


class CounselJourney(TestCase):
    @patch("django.utils.timezone.now", return_value=datetime(
        2026, 12, 22, 12, tzinfo=ZoneInfo("Asia/Kolkata")
    ))
    def test_profile_to_match_and_changed_evidence(self, now):
        Source.objects.create(name="UPSC", code="UPSC")
        call_command("stage_upsc_15_2026", stage=True, stdout=StringIO())
        Post.objects.update(confidence="high", needs_review=False)
        post = Post.objects.get()
        publish_notification(post.notification_id)
        user = User.objects.create_user(email="law@example.invalid", password=None)
        self.client.force_login(user)
        payload = {
            "dob": "1992-05-01", "category": "General", "indian_citizen": "on",
            "documented_legal_service": "on", "law_degree_date": "2015-01-01",
            "work-TOTAL_FORMS": "1", "work-INITIAL_FORMS": "0",
            "work-0-start": "2016-01-01", "work-0-end": "2024-01-01",
            "work-0-kind": "professional", "work-0-area": "judicial",
        }
        self.assertEqual(self.client.post("/profiles/", payload).status_code, 302)
        self.assertContains(self.client.get("/profiles/"), "2015-01-01")
        profile = Profile.objects.get(user=user)
        self.assertEqual(self.client.get("/dashboard/discover/").context["counts"]["eligible"], 1)
        filters = {"profile": profile.pk, "service_only": "on"}
        self.assertContains(self.client.get("/dashboard/discover/", filters),
                            "listed duration for legal service")
        self.assertEqual(process_recruitment_alerts(user_id=user.pk)["created"], 1)
        result = evaluate_for_user(user, profile.pk, post.pk)
        self.assertEqual(result.verdict, "eligible")
        from eligibility.tracking import update_tracking
        from recruitment.models import PreparationResource

        update_tracking(user, result.pk, "applied")
        post.refresh_from_db()
        guide = PreparationResource(post=post, kind="guide", title="Selection and documents",
                                    url=post.notification.url, section="Pages 4 and 7–12")
        guide.verify()
        guide.save()
        page = self.client.get(f"/applications/{result.pk}/")
        self.assertContains(page, "your application is for 26121501212")
        self.assertContains(page, "#page=11")
        self.assertNotContains(page, "Selection stages")
        Source.objects.update(code=None)
        self.assertContains(self.client.get(f"/applications/{result.pk}/"), "preparation checklist")
        Source.objects.update(code="SSC")
        self.assertNotContains(self.client.get(f"/applications/{result.pk}/"), "preparation checklist")
        Source.objects.update(code="UPSC")
        post.resources.update(section="Pending review")
        self.assertNotContains(self.client.get(f"/applications/{result.pk}/"), "preparation checklist")
        payload["work-INITIAL_FORMS"] = "1"
        del payload["documented_legal_service"]
        self.assertEqual(self.client.post("/profiles/", payload).status_code, 302)
        result.refresh_from_db()
        self.assertTrue(result_is_stale(result))
        self.assertEqual(evaluate_for_user(user, profile.pk, post.pk).verdict, "check")
        response = self.client.get("/dashboard/discover/", filters)
        self.assertContains(response, "listed duration for legal service")
        self.assertEqual(response.context["counts"]["check"], 1)
