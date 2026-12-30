"""Phase 6 deterministic rules, original-engine parity and Django integration."""

import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import OperationalError, close_old_connections, connection
from django.http import Http404
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile, User
from eligibility.evaluator import (
    Evaluator,
    NotificationInput,
    PostInput,
    ProfileInput,
    resolve_ladder_level,
)
from eligibility.models import EligibilityResult
from eligibility.parity import GOLDEN_PATH, run_parity
from eligibility.services import evaluate_for_user, input_fingerprint, result_is_stale
from recruitment.models import Notification, Post


class EligibilityRuleTests(SimpleTestCase):
    def setUp(self):
        self.today = date(2026, 7, 1)
        self.notice = NotificationInput(age_cutoff_date=self.today, last_date=self.today)
        self.post = PostInput(
            notification=self.notice,
            age_min=18,
            age_max=30,
            required_degree="Bachelor",
            confidence="high",
        )
        self.profile = ProfileInput(
            dob=date(2000, 7, 1),
            category="General",
            degree="B.Tech",
            education_level="Bachelor",
            percentage=65,
            branch="Computer Science",
            state="Tamil Nadu",
            gender="Male",
            experience="2 years",
        )

    def evaluate(self, profile=None, post=None):
        return Evaluator().evaluate(profile or self.profile, post or self.post, today=self.today)

    def criterion(self, name, *, profile=None, post=None):
        return next(
            check for check in self.evaluate(profile, post).checks if check.criterion == name
        )

    def test_all_verdicts_and_rule_order(self):
        self.assertEqual(self.evaluate().verdict, "eligible")
        self.assertEqual(
            self.evaluate(replace(self.profile, dob=date(1980, 1, 1))).verdict, "not_eligible"
        )
        self.assertEqual(self.evaluate(replace(self.profile, category=None)).verdict, "check")
        self.assertEqual(
            [check.criterion for check in self.evaluate().checks],
            ["age", "gender", "education", "branch", "percentage", "state", "experience"],
        )

    def test_age_boundaries_and_leap_day_completed_years(self):
        for dob, passed in (
            (date(1996, 7, 1), True),
            (date(1996, 7, 2), True),
            (date(1996, 6, 30), True),
            (date(1995, 7, 1), False),
            (date(2008, 7, 2), False),
        ):
            with self.subTest(dob=dob):
                self.assertIs(
                    self.criterion("age", profile=replace(self.profile, dob=dob)).passed, passed
                )
        self.assertEqual(Evaluator._compute_age(date(2000, 2, 29), date(2026, 2, 28)), 25)
        self.assertEqual(Evaluator._compute_age(date(2000, 2, 29), date(2026, 3, 1)), 26)

    def test_age_concessions_need_notification_evidence(self):
        for category in ("General", "EWS", "OBC", "SC", "ST"):
            for disabled in (True, False):
                with self.subTest(category=category, disabled=disabled):
                    profile = replace(self.profile, category=category, pwd=disabled)
                    self.assertIs(self.criterion("age", profile=profile).passed, True)
                    older = replace(profile, dob=date(1995, 7, 1))
                    expected = None if disabled or category in {"OBC", "SC", "ST"} else False
                    self.assertIs(self.criterion("age", profile=older).passed, expected)

    def test_ex_serviceman_and_missing_age_inputs(self):
        self.assertIsNone(
            self.criterion(
                "age", profile=replace(self.profile, dob=date(1980, 1, 1), ex_serviceman=True)
            ).passed
        )
        for profile in (
            replace(self.profile, dob=None),
            replace(self.profile, category=None),
            replace(self.profile, category="Unknown"),
        ):
            self.assertIsNone(self.criterion("age", profile=profile).passed)
        for post in (
            replace(self.post, age_max=None),
            replace(self.post, notification=replace(self.notice, age_cutoff_date=None)),
        ):
            self.assertIsNone(self.criterion("age", post=post).passed)

    def test_education_hierarchy_specialization_and_missing(self):
        for degree, level, required, passed in (
            ("M.Sc", "Master", "Bachelor", True),
            ("B.Tech", "Bachelor", "10th", True),
            ("12th", "12th", "Master", False),
            ("B.A.", "Bachelor", "MCA", False),
            ("MCA", "Master", "MCA", True),
            (None, None, "Bachelor", None),
            ("B.Tech", "Bachelor", None, None),
        ):
            self.assertIs(
                self.criterion(
                    "education",
                    profile=replace(self.profile, degree=degree, education_level=level),
                    post=replace(self.post, required_degree=required),
                ).passed,
                passed,
            )
        self.assertIsNone(resolve_ladder_level("must be available; contact me"))
        self.assertEqual(resolve_ladder_level("10th", "Master"), 5)

    def test_branch_word_boundaries_lists_ambiguity_and_missing(self):
        for required, candidate, passed in (
            ("Any", None, True),
            ("Botany", "Computer Science", False),
            ("Metallurgy", "Computer Science", False),
            ("Computer Science, Electronics", "Computer Science", True),
            ("Computer Science Engineering", "Computer Science", None),
            ("Computer Science", None, None),
        ):
            self.assertIs(
                self.criterion(
                    "branch",
                    profile=replace(self.profile, branch=candidate),
                    post=replace(self.post, required_branch=required),
                ).passed,
                passed,
            )

    def test_percentage_cgpa_and_sc_st_relaxation(self):
        post = replace(self.post, min_percentage=60)
        for profile, description, passed in (
            (replace(self.profile, percentage=60), None, True),
            (replace(self.profile, percentage=59), None, False),
            (replace(self.profile, percentage=None), None, None),
            (replace(self.profile, percentage=None, cgpa=9), None, None),
            (replace(self.profile, percentage=55, category="SC"), None, None),
            (replace(self.profile, percentage=55, category="ST"), "marks relaxation", None),
            (replace(self.profile, percentage=54, category="SC"), "marks relaxation", None),
        ):
            self.assertIs(
                self.criterion(
                    "percentage", profile=profile, post=replace(post, description=description)
                ).passed,
                passed,
            )

    def test_gender_and_domicile(self):
        for restriction, gender, passed in (
            (None, None, True),
            ("Both", None, True),
            ("Female only", "Male", False),
            ("Female only", "Female", True),
            ("Female only", None, None),
            ("shall", "Male", None),
        ):
            self.assertIs(
                self.criterion(
                    "gender",
                    profile=replace(self.profile, gender=gender),
                    post=replace(self.post, gender_restriction=restriction),
                ).passed,
                passed,
            )
        for restriction, state, passed in (
            ("All India", None, True),
            ("Open only to residents of Tamil Nadu", "Tamil Nadu", True),
            ("Open only to residents of Tamil Nadu", "Kerala", False),
            ("Tamil Nadu", None, None),
        ):
            self.assertIs(
                self.criterion(
                    "state",
                    profile=replace(self.profile, state=state),
                    post=replace(self.post, state_restriction=restriction),
                ).passed,
                passed,
            )

    def test_experience_units_and_unknown_requirements(self):
        for required, candidate, passed in (
            ("10 years", "Fresher", False),
            ("0 years", None, True),
            ("1 year", "12 months", True),
            ("2 years", "18 months", False),
            ("1 year 6 months", "1 year 6 months", True),
            ("2 years", None, None),
            ("Relevant professional work", "2 years", None),
        ):
            self.assertIs(
                self.criterion(
                    "experience",
                    profile=replace(self.profile, experience=candidate),
                    post=replace(self.post, experience=required),
                ).passed,
                passed,
            )

    def test_aggregation_overrides_deadline_and_confidence(self):
        for post, verdict in (
            (replace(self.post, confidence=None), "check"),
            (replace(self.post, needs_review=True), "check"),
            (replace(self.post, notification=replace(self.notice, last_date=None)), "check"),
            (
                replace(
                    self.post,
                    notification=replace(self.notice, last_date=self.today - timedelta(days=1)),
                ),
                "not_eligible",
            ),
            (
                replace(self.post, notification=replace(self.notice, status="cancelled")),
                "not_eligible",
            ),
            (
                replace(self.post, notification=replace(self.notice, status="corrigendum")),
                "check",
            ),
            (replace(self.post, notification=replace(self.notice, status="error")), "check"),
        ):
            self.assertEqual(self.evaluate(post=post).verdict, verdict)
        # An explicit failure outranks incomplete education and confidence.
        result = self.evaluate(
            replace(self.profile, dob=date(1980, 1, 1), degree=None, education_level=None)
        )
        self.assertEqual(result.verdict, "not_eligible")
        self.assertEqual(len(result.reasons), 1)
        self.assertIn("exceeds", result.reasons[0])

    def test_clause_verification_and_structured_fallback(self):
        post = replace(
            self.post,
            source_clause="Age 18-30.",
            source_page=3,
            notification=replace(self.notice, raw_text="Official: Age 18-30."),
        )
        self.assertEqual(
            self.evaluate(post=post).quoted_clause, 'Verbatim clause (Page 3): "Age 18-30."'
        )
        quote = self.evaluate(post=replace(post, source_clause="fabricated")).quoted_clause
        self.assertNotIn("fabricated", quote)
        self.assertIn("Age: 18-30", quote)
        self.assertNotIn(
            "Verbatim",
            self.evaluate(post=replace(post, notification=self.notice)).quoted_clause,
        )

    def test_criteria_hash_exact_legacy_payload(self):
        values = [
            "18",
            "30",
            "Bachelor",
            "",
            "",
            "",
            "",
            "",
            str(self.today),
            str(self.today),
            "new",
        ]
        expected = hashlib.sha256("|".join(values).encode()).hexdigest()
        self.assertEqual(self.evaluate().criteria_hash, expected)
        self.assertEqual(
            self.evaluate().criteria_hash,
            self.evaluate(post=replace(self.post, confidence="low")).criteria_hash,
        )

    def test_golden_and_supplemental_parity_without_database(self):
        before = GOLDEN_PATH.read_bytes()
        report = run_parity()
        self.assertEqual(report["golden_notifications"], 3)
        self.assertGreater(report["golden_comparisons"], 500)
        self.assertGreater(report["supplemental_comparisons"], 400)
        # The original oracle accepts assumed concessions and broad degree matches.
        # No revised decision may flip to a definitive outcome in this corpus.
        transitions = Counter(
            (change["original"], change["django"])
            for row in report["mismatches"]
            if (change := row["differences"].get("verdict"))
        )
        self.assertEqual(transitions, {("eligible", "check"): 195, ("not_eligible", "check"): 82})
        self.assertTrue(
            report["matches_v2_baseline"], "Inspect scripts/evaluate_eligibility_parity.py output"
        )
        self.assertEqual(GOLDEN_PATH.read_bytes(), before)


class EligibilityIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            email="eligibility-owner@example.com", password="Password123!"
        )
        cls.other = User.objects.create_user(
            email="eligibility-other@example.com", password="Password123!"
        )
        cls.today = timezone.localdate()
        cls.profile = Profile.objects.create(
            user=cls.user,
            dob=date(2000, 1, 1),
            category="General",
            degree="B.Tech",
            profile_name="Primary",
        )
        cls.other_profile = Profile.objects.create(
            user=cls.other, dob=date(2000, 1, 1), category="General", degree="Master"
        )
        cls.notification = Notification.objects.create(
            review_state="approved",
            title="Phase 6 recruitment",
            url="https://ssc.gov.in/notice",
            age_cutoff_date=cls.today,
            last_date=cls.today + timedelta(days=10),
            raw_text="Official age: 18 to 30.",
        )
        cls.post = Post.objects.create(
            notification=cls.notification,
            post_name="Officer",
            age_min=18,
            age_max=30,
            required_degree="Bachelor",
            confidence="high",
            source_clause="18 to 30.",
            source_page=1,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def route(self, name, pk=None):
        return reverse(f"eligibility:{name}", args=[pk] if pk is not None else [])

    def evaluate(self):
        return evaluate_for_user(self.user, self.profile.pk, self.post.pk)

    def test_recheck_preserves_previous_evidence_and_tracking(self):
        verified = timezone.now().replace(microsecond=123456)
        legacy = EligibilityResult.objects.create(
            profile=self.profile,
            post=self.post,
            verdict="check",
            reasons="Original fixture evidence",
            result_status="applied",
            application_ref="fixture-reference",
            last_verified=verified,
        )
        current = self.evaluate()
        self.assertEqual(current.pk, legacy.pk)
        self.assertEqual(current.result_status, "applied")
        self.assertEqual(current.application_ref, "fixture-reference")
        updated, original = current.decision_versions.all()
        self.assertEqual(original.evidence["reasons"], "Original fixture evidence")
        self.assertIsNone(original.rule_version)
        self.assertEqual(original.checked_on, legacy.checked_on)
        self.assertEqual(original.evidence["last_verified"], verified.isoformat())
        self.assertEqual(updated.evidence["verdict"], current.verdict)
        self.assertEqual(updated.rule_version, 8)
        self.assertContains(
            self.client.get(self.route("result", current.pk)), "Original fixture evidence"
        )
        other = Client()
        other.force_login(self.other)
        self.assertEqual(other.get(self.route("result", current.pk)).status_code, 404)

    def test_persistence_and_repeated_evaluation_preserve_application_fields(self):
        result = self.evaluate()
        self.assertEqual(result.verdict, "eligible")
        self.assertEqual(len(result.checks), 7)
        self.assertIn("Verbatim clause (Page 1)", result.quoted_clause)
        result.result_status = "applied"
        result.application_ref = "KEEP123"
        result.application_notes = "Keep notes"
        result.applied_on = timezone.now()
        result.save()
        again = self.evaluate()
        self.assertEqual(again.pk, result.pk)
        self.assertEqual(EligibilityResult.objects.count(), 1)
        self.assertEqual(again.result_status, "applied")
        self.assertEqual(again.application_ref, "KEEP123")
        self.assertEqual(again.application_notes, "Keep notes")
        self.assertEqual(again.applied_on, result.applied_on)

    def test_profile_changes_stale_and_re_evaluate(self):
        result = self.evaluate()
        self.assertFalse(result_is_stale(result))
        self.profile.dob = date(1980, 1, 1)
        self.profile.save()
        result = EligibilityResult.objects.select_related("profile", "post__notification").get(
            pk=result.pk
        )
        self.assertTrue(result_is_stale(result))
        self.assertContains(self.client.get(self.route("result", result.pk)), "needs re-evaluation")
        updated = self.evaluate()
        self.assertEqual(updated.verdict, "not_eligible")
        self.assertEqual(updated.criteria_hash, result.criteria_hash)
        self.assertNotEqual(updated.input_hash, result.input_hash)

    def test_all_omitted_legacy_hash_fields_invalidate_input_fingerprint(self):
        original = input_fingerprint(self.profile, self.post)
        for field, value in (
            ("qualification_text", "New qualification"),
            ("description", "relaxation"),
            ("confidence", "low"),
            ("needs_review", True),
            ("source_clause", "New quote"),
            ("source_page", 9),
        ):
            with self.subTest(field=field):
                previous = getattr(self.post, field)
                setattr(self.post, field, value)
                self.assertNotEqual(input_fingerprint(self.profile, self.post), original)
                setattr(self.post, field, previous)
        self.notification.raw_text = "New source evidence"
        self.post.notification = self.notification
        self.assertNotEqual(input_fingerprint(self.profile, self.post), original)

    def test_criteria_confidence_review_and_deadline_re_evaluation(self):
        result = self.evaluate()
        self.post.age_max = 20
        self.post.save()
        updated = self.evaluate()
        self.assertEqual(updated.verdict, "not_eligible")
        self.assertNotEqual(updated.criteria_hash, result.criteria_hash)
        self.post.age_max = 30
        self.post.confidence = "low"
        self.post.save()
        self.assertEqual(self.evaluate().verdict, "check")
        self.post.confidence = "high"
        self.post.needs_review = True
        self.post.save()
        self.assertEqual(self.evaluate().verdict, "check")
        self.notification.status = "cancelled"
        self.notification.save()
        self.assertEqual(self.evaluate().verdict, "not_eligible")

    def test_date_change_and_legacy_records_are_stale(self):
        result = self.evaluate()
        with patch(
            "eligibility.services.evaluation_date", return_value=self.today + timedelta(days=1)
        ):
            self.assertTrue(result_is_stale(result))
        result.input_hash = ""
        result.checks = []
        result.save()
        self.assertContains(self.client.get(self.route("result", result.pk)), "older evaluation")

    def test_long_explanations_and_clauses_not_truncated(self):
        self.post.source_clause = "Official evidence " * 100
        self.notification.raw_text = self.post.source_clause
        self.post.required_branch = "Engineering"
        self.post.save()
        self.notification.save()
        result = self.evaluate()
        self.assertGreater(len(result.quoted_clause), 500)
        self.assertIn(self.post.source_clause.strip(), result.quoted_clause)
        self.profile.category = None
        self.profile.degree = None
        self.profile.education_level = "Unmapped"
        self.profile.gender = None
        self.profile.state = None
        self.profile.branch = None
        self.profile.experience = None
        self.profile.save()
        self.post.required_degree = None
        self.post.qualification_text = "Unknown professional qualification " * 14
        self.post.required_branch = "Specific discipline"
        self.post.gender_restriction = "Female only"
        self.post.state_restriction = "Open only to permanent residents of Tamil Nadu"
        self.post.experience = "Relevant professional engineering experience"
        self.post.save()
        self.assertGreater(len(self.evaluate().reasons), 1000)

    def test_get_does_not_write_and_post_redirects_to_explanations(self):
        response = self.client.get(self.route("evaluate", self.post.pk))
        self.assertContains(response, "Primary")
        self.assertFalse(EligibilityResult.objects.exists())
        response = self.client.post(
            self.route("evaluate", self.post.pk), {"profile": self.profile.pk}, follow=True
        )
        for text in (
            "Eligible",
            "Rule-by-rule explanations",
            "Age",
            "Recruitment evidence",
            "Re-evaluate this profile",
        ):
            self.assertContains(response, text)
        result = EligibilityResult.objects.get()
        response = self.client.get(self.route("result", result.pk))
        self.assertEqual(response.status_code, 200)

    def test_multiple_profile_selection_and_profileless_state(self):
        second = Profile.objects.create(
            user=self.user,
            dob=date(1980, 1, 1),
            profile_name="Second profile",
            category="General",
            degree="Bachelor",
        )
        response = self.client.get(self.route("evaluate", self.post.pk))
        self.assertContains(response, "Second profile")
        self.client.post(self.route("evaluate", self.post.pk), {"profile": second.pk})
        self.assertEqual(EligibilityResult.objects.get().verdict, "not_eligible")
        self.assertContains(
            self.client.get(self.route("evaluate", self.post.pk), {"profile": second.pk}),
            "View previous evaluation",
        )
        Profile.objects.filter(user=self.user).delete()
        self.assertContains(
            self.client.get(self.route("evaluate", self.post.pk)), "Create your candidate profile"
        )

    def test_cross_user_and_orphan_access_blocked_in_form_service_history_and_detail(self):
        other_result = evaluate_for_user(self.other, self.other_profile.pk, self.post.pk)
        for profile_id in (self.other_profile.pk, 999999, "abc", -1, ""):
            self.assertEqual(
                self.client.post(
                    self.route("evaluate", self.post.pk), {"profile": profile_id}
                ).status_code,
                400,
            )
        with self.assertRaises(Http404):
            evaluate_for_user(self.user, self.other_profile.pk, self.post.pk)
        orphan = Profile.objects.create(user=None, dob=date(2000, 1, 1))
        with self.assertRaises(Http404):
            evaluate_for_user(self.user, orphan.pk, self.post.pk)
        self.assertEqual(self.client.get(self.route("result", other_result.pk)).status_code, 404)
        self.assertNotContains(self.client.get(self.route("history")), "Officer")
        self.assertEqual(EligibilityResult.objects.count(), 1)

    def test_authentication_csrf_and_http_methods(self):
        result = self.evaluate()
        self.client.logout()
        for route in (
            self.route("history"),
            self.route("result", result.pk),
            self.route("evaluate", self.post.pk),
        ):
            self.assertEqual(self.client.get(route).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(
            client.post(
                self.route("evaluate", self.post.pk), {"profile": self.profile.pk}
            ).status_code,
            403,
        )
        client.get(self.route("evaluate", self.post.pk))
        token = client.cookies["csrftoken"].value
        self.assertEqual(
            client.post(
                self.route("evaluate", self.post.pk),
                {"profile": self.profile.pk},
                HTTP_X_CSRFTOKEN=token,
            ).status_code,
            302,
        )
        self.assertEqual(
            client.post(self.route("history"), HTTP_X_CSRFTOKEN=token).status_code, 405
        )
        self.assertEqual(
            client.post(self.route("result", result.pk), HTTP_X_CSRFTOKEN=token).status_code, 405
        )

    def test_missing_deleted_posts_results_and_profile(self):
        for name, pk in (("result", 999999), ("evaluate", 999999)):
            self.assertEqual(self.client.get(self.route(name, pk)).status_code, 404)
        result = self.evaluate()
        self.post.delete()
        self.assertEqual(self.client.get(self.route("result", result.pk)).status_code, 404)

    def test_incomplete_profile_and_escaped_explanations(self):
        self.profile.category = None
        self.profile.degree = "<script>alert(1)</script>"
        self.profile.save()
        self.post.required_degree = None
        self.post.qualification_text = "<script>Requirement</script>"
        self.post.save()
        result = self.evaluate()
        self.assertEqual(result.verdict, "check")
        response = self.client.get(self.route("result", result.pk))
        self.assertNotContains(response, "<script>")
        self.assertContains(response, "Check Required")

    def test_database_failure_rolls_back_and_shows_generic_error(self):
        with (
            self.assertLogs("eligibility.views", level="ERROR"),
            patch(
                "eligibility.services.EligibilityResult.objects.update_or_create",
                side_effect=OperationalError("secret internal SQL"),
            ),
        ):
            response = self.client.post(
                self.route("evaluate", self.post.pk), {"profile": self.profile.pk}
            )
        self.assertEqual(response.status_code, 503)
        self.assertContains(response, "Please try again", status_code=503)
        self.assertNotContains(response, "secret internal SQL", status_code=503)
        self.assertFalse(EligibilityResult.objects.exists())

    def test_history_pagination_ownership_and_no_n_plus_one(self):
        self.evaluate()
        for index in range(22):
            post = Post.objects.create(notification=self.notification, post_name=f"Post {index}")
            EligibilityResult.objects.create(profile=self.profile, post=post, verdict="check")
        # Authenticated requests add the existing auth/session queries. Count stays
        # constant regardless of how many profile/post/notification rows are rendered.
        with self.assertNumQueries(5):
            response = self.client.get(self.route("history"))
        self.assertEqual(len(response.context["page_obj"]), 20)
        self.assertEqual(
            len(self.client.get(self.route("history"), {"page": 2}).context["page_obj"]), 3
        )


class ConcurrentEvaluationTests(TransactionTestCase):
    def test_concurrent_evaluations_use_one_unique_result(self):
        self.assertEqual(connection.vendor, "postgresql")
        user = User.objects.create_user(
            email="concurrent-phase6@example.com", password="Password123!"
        )
        profile = Profile.objects.create(
            user=user, dob=date(2000, 1, 1), category="General", degree="Bachelor"
        )
        notification = Notification.objects.create(
            review_state="approved",
            title="Concurrent notice",
            url="https://ssc.gov.in/n",
            age_cutoff_date=date(2026, 7, 1),
            last_date=timezone.localdate() + timedelta(days=3),
        )
        post = Post.objects.create(
            notification=notification,
            post_name="Concurrent officer",
            age_min=18,
            age_max=30,
            required_degree="Bachelor",
            confidence="high",
        )
        barrier = Barrier(2)

        def worker():
            close_old_connections()
            try:
                owner = User.objects.get(pk=user.pk)
                barrier.wait(timeout=15)
                result = evaluate_for_user(owner, profile.pk, post.pk)
                return result.pk, result.verdict
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(worker) for _ in range(2)]
            results = [future.result(timeout=30) for future in futures]
        self.assertEqual(results[0], results[1])
        self.assertEqual(EligibilityResult.objects.filter(profile=profile, post=post).count(), 1)
