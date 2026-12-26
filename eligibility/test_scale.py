"""Opt-in end-to-end discovery measurements on synthetic PostgreSQL data."""

from datetime import timedelta
import gc
import json
import os
from statistics import median
from time import perf_counter
import tracemalloc
from unittest import skipUnless

from django.db import connection
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile, User
from eligibility.models import EligibilityResult
from eligibility.services import evaluation_date
from recruitment.models import Notification, Post


@skipUnless(os.getenv("GOVMATCH_SCALE") == "1", "Opt-in catalogue measurements")
class DiscoveryScale(TestCase):
    def setUp(self):
        self.assertEqual(connection.vendor, "postgresql")
        self.assertEqual(connection.settings_dict["NAME"], os.getenv("GOVMATCH_FRESH_TEST_DB"))
        self.today = evaluation_date()
        user = User.objects.create_user(email="catalogue@example.invalid", password=None)
        self.profile = Profile.objects.create(
            user=user, dob=self.today - timedelta(days=9000), category="General",
            degree="B.Tech", branch="Computer Science", experience="2 years",
        )
        self.client.force_login(user)
        self.url = reverse("eligibility:discover")

    def populate(self, count, size):
        clause = "Age 18 to 30."
        text = "A" * (size - len(clause)) + clause
        notices = Notification.objects.bulk_create([
            Notification(title=f"Example {i}", url=f"https://ssc.gov.in/example{i}.pdf",
                         last_date=self.today + timedelta(days=1), age_cutoff_date=self.today,
                         review_state="approved", raw_text=text)
            for i in range(count)
        ], batch_size=20)
        routes = {
            "common": "Recognized engineering degree.", "reference": "Example, page 1.",
            "limits": {"general": 30},
            "routes": [{"label": "Industry practice", "years": 1},
                       {"label": "Research", "years": 3}],
        }
        Post.objects.bulk_create([
            Post(notification=n, post_name=f"Officer {j}", age_min=18, age_max=30,
                 required_degree="Bachelor", confidence="high", source_clause=clause,
                 pathways=routes if j % 2 else {})
            for n in notices for j in range(10)
        ], batch_size=200)

    def measure(self, count, size):
        def request():
            response = self.client.get(self.url, {"profile": self.profile.pk})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["counts"], {
                "eligible": count * 5, "check": count * 5, "not_eligible": 0,
            })
            self.assertEqual(len(response.context["page_obj"]), 15)
            self.assertContains(response, "Verbatim clause")

        request()
        queries = 0

        def count_sql(execute, sql, params, many, context):
            nonlocal queries
            queries += 1
            return execute(sql, params, many, context)

        with connection.execute_wrapper(count_sql):
            request()
        self.assertGreater(queries, 0)
        samples = []
        for _ in range(5):
            gc.collect()
            start = perf_counter()
            request()
            samples.append(round(1000 * (perf_counter() - start), 1))
        gc.collect()
        tracemalloc.start()
        try:
            request()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertFalse(EligibilityResult.objects.exists())
        print("DISCOVERY", json.dumps({
            "posts": count * 10, "characters_per_notice": size, "queries": queries,
            "median_ms": median(samples), "samples_ms": samples,
            "peak_mib": round(peak / 1024**2, 2),
        }), flush=True)

    def test_catalogue(self):
        previous = 0
        for count in (10, 100, 500):
            self.populate(count - previous, 32768)
            self.measure(count, 32768)
            previous = count

    def test_long_documents(self):
        self.populate(100, 262144)
        self.measure(100, 262144)
