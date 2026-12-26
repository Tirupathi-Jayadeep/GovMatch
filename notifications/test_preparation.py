from datetime import timedelta

from django.core import mail
from django.urls import reverse

from accounts.models import Profile
from eligibility.tracking import update_tracking
from notifications.models import Alert
from notifications.services import deliver_pending_alerts, process_preparation_alerts
from notifications.test_phase8 import Phase8Fixtures
from recruitment.models import PreparationResource


class PreparationTests(Phase8Fixtures):
    def setUp(self):
        super().setUp()
        self.application = self.tracked("applied")
        self.tracking = reverse("eligibility:tracking", args=[self.application.pk])
        self.alerts = reverse("notifications:list") + "?type=preparation"
        self.post.refresh_from_db()
        self.resource = PreparationResource(
            post=self.post, kind="syllabus", title="Official topics",
            url="https://ssc.gov.in/paper.pdf", section="Page 7",
        )
        self.review()

    def review(self):
        self.resource.verify()
        self.resource.save()

    def test_applied_owner_after_deadline_and_duplicate_profiles(self):
        self.tracked("saved", user=self.other, profile=self.other_profile)
        second = Profile.objects.create(user=self.user, dob=self.profile.dob, degree="B.Tech")
        self.tracked("applied", profile=second)
        self.post.notification.last_date = self.today - timedelta(days=1)
        self.post.notification.save()
        self.review()
        self.assertEqual(process_preparation_alerts(), {"resources": 1, "created": 1})
        self.assertEqual(process_preparation_alerts()["created"], 0)
        alert = Alert.objects.get()
        self.assertEqual(alert.user_id, self.user.pk)
        self.assertEqual(alert.email_state, "suppressed")
        self.assertContains(self.client.get(self.alerts), self.tracking + "#preparation")
        self.assertContains(self.client.get(reverse("eligibility:applied")), self.tracking + "#preparation")
        self.assertContains(self.client.get(self.tracking), "Official topics")
        self.assertContains(self.client.get(self.tracking), "exam pattern")
        Alert.objects.update(email_state="pending")
        self.assertEqual(deliver_pending_alerts()["suppressed"], 1)
        self.assertFalse(mail.outbox)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(self.alerts), "Official topics")
        self.assertEqual(self.client.get(self.tracking).status_code, 404)

    def test_resource_edits_need_review_even_for_same_official_host(self):
        self.assertEqual(process_preparation_alerts()["created"], 1)
        for field, change in [("url", "https://ssc.gov.in/second.pdf"),
                              ("section", "Page 11"), ("kind", "pattern"), ("title", "New title")]:
            with self.subTest(field=field):
                PreparationResource.objects.filter(pk=self.resource.pk).update(**{field: change})
                self.resource.refresh_from_db()
                self.assertContains(self.client.get(self.tracking), "No verified preparation")
                self.assertEqual(process_preparation_alerts()["resources"], 0)
                self.review()
                self.assertEqual(process_preparation_alerts()["created"], 1)
                self.review()
                self.assertEqual(process_preparation_alerts()["created"], 0)

    def test_current_revision_and_withdrawn_review(self):
        notice = self.post.notification
        notice.status = "corrigendum"
        notice.save()
        self.assertEqual(process_preparation_alerts()["resources"], 0)
        self.review()
        self.assertEqual(process_preparation_alerts()["created"], 1)
        for changes in ({"review_state": "pending"}, {"status": "cancelled"}, {"is_current": False}):
            notice.refresh_from_db()
            notice.status, notice.review_state, notice.is_current = "corrigendum", "approved", True
            for field, value in changes.items():
                setattr(notice, field, value)
            notice.save()
            self.review()
            self.assertEqual(process_preparation_alerts()["created"], 0)
            self.assertNotContains(self.client.get(self.tracking), "Official topics")

    def test_preferences_and_tracking_change(self):
        self.user.notification_pref_profile_updates = False
        self.user.save()
        self.assertEqual(process_preparation_alerts()["created"], 0)
        self.user.notification_pref_profile_updates = True
        self.user.save()
        self.assertEqual(process_preparation_alerts(user_id=self.other.pk)["created"], 0)
        self.assertEqual(process_preparation_alerts(user_id=self.user.pk)["created"], 1)
        update_tracking(self.user, self.application.pk, "pending")
        self.assertNotContains(self.client.get(self.alerts), "#preparation")
        self.assertNotContains(self.client.get(self.tracking), "Official topics")
        self.resource.section = "Page 10"
        self.review()
        self.assertEqual(process_preparation_alerts()["created"], 0)
