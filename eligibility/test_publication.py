"""Pending recruitment never becomes dashboard content through historical results."""

from notifications.test_phase8 import Phase8Fixtures
from eligibility.models import EligibilityResult
from recruitment.models import Notification


class DashboardPublicationTests(Phase8Fixtures):
    def test_pending_and_rejected_results_alerts_counts_search_and_sources_are_hidden(self):
        result = self.tracked("saved")
        self.alert()
        snapshot = EligibilityResult.objects.values().get(pk=result.pk)
        for state in ("pending", "rejected"):
            Notification.objects.filter(pk=self.notice.pk).update(review_state=state)
            for path in ("/dashboard/", "/dashboard/saved/", "/dashboard/applied/"):
                response = self.client.get(path, {"verdict_filter": "all", "search": "SSC"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["page_obj"].paginator.count, 0)
                self.assertEqual(response.context["counts"]["total"], 0)
                self.assertEqual(list(response.context["recent_results"]), [])
                self.assertEqual(list(response.context["recent_alerts"]), [])
                self.assertEqual(response.context["unread_count"], 0)
                self.assertFalse(response.context["sources"].exists())
                self.assertFalse(response.context["form"].fields["source_filter"].queryset.exists())
                self.assertNotContains(response, self.notice.title)
            self.assertEqual(self.client.get("/notifications/json", {"q": "SSC"}).json()["count"], 0)
        self.assertEqual(EligibilityResult.objects.values().get(pk=result.pk), snapshot)
        # Historical, owner-scoped evidence is preserved independently of discovery.
        self.assertEqual(self.client.get(f"/eligibility/results/{result.pk}/").status_code, 200)
