"""Phase 3 tests for eligibility app (EligibilityResult) on PostgreSQL."""

from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection
from django.test import TestCase
from django.utils import timezone

from accounts.models import Profile
from eligibility.models import EligibilityResult
from recruitment.models import Notification, Post


User = get_user_model()


class EligibilityResultModelTests(TestCase):
    """Verify EligibilityResult schema, PostgreSQL varchar sizing, unique constraint, and cascades."""

    def setUp(self):
        self.user = User.objects.create_user(email="cand@example.com", password="Password123!")
        self.profile = Profile.objects.create(
            user=self.user,
            dob=date(1998, 5, 15),
            category="OBC",
            degree="B.Tech",
        )
        self.notif = Notification.objects.create(
            review_state="approved",
            title="RRB CEN 01/2026",
            url="https://www.rrcb.gov.in/cen01.pdf",
            last_date=date(2026, 12, 31),
        )
        self.post = Post.objects.create(
            notification=self.notif,
            post_name="Junior Engineer",
            age_min=18,
            age_max=33,
            confidence=Post.Confidence.HIGH,
        )

    def test_all_verdict_values_fit_strict_postgresql_varchar(self):
        """All verdicts including 12-char 'not_eligible' store cleanly in PostgreSQL."""
        res = EligibilityResult.objects.create(
            profile=self.profile,
            post=self.post,
            verdict=EligibilityResult.Verdict.NOT_ELIGIBLE,
            reasons="Age exceeds maximum limit",
            result_status=EligibilityResult.ResultStatus.APPLIED,
            applied_on=timezone.now(),
            application_ref="RRB/2026/001",
            application_notes="Submitted portal receipt",
        )
        res.refresh_from_db()
        self.assertEqual(res.verdict, "not_eligible")
        self.assertEqual(res.result_status, "applied")
        self.assertTrue(timezone.is_aware(res.checked_on))

    def test_unique_constraint_uq_profile_post_enforced(self):
        """Duplicate (profile, post) pairs must trigger PostgreSQL UniqueConstraint violation."""
        EligibilityResult.objects.create(
            profile=self.profile,
            post=self.post,
            verdict=EligibilityResult.Verdict.ELIGIBLE,
        )
        with self.assertRaises(IntegrityError):
            EligibilityResult.objects.create(
                profile=self.profile,
                post=self.post,
                verdict=EligibilityResult.Verdict.CHECK,
            )

    def test_cascade_deletes_from_profile_and_post(self):
        """Deleting either Profile or Post cascades cleanly to EligibilityResult."""
        post2 = Post.objects.create(notification=self.notif, post_name="Technician Grade III")
        r1 = EligibilityResult.objects.create(
            profile=self.profile,
            post=self.post,
            verdict=EligibilityResult.Verdict.CHECK,
        )
        r2 = EligibilityResult.objects.create(
            profile=self.profile,
            post=post2,
            verdict=EligibilityResult.Verdict.ELIGIBLE,
        )

        post2.delete()
        self.assertFalse(EligibilityResult.objects.filter(pk=r2.pk).exists())
        self.assertTrue(EligibilityResult.objects.filter(pk=r1.pk).exists())

        self.profile.delete()
        self.assertFalse(EligibilityResult.objects.filter(pk=r1.pk).exists())

    def test_eligibility_postgres_constraints_and_indexes_exist(self):
        """Verify uq_profile_post and composite indexes exist in PostgreSQL."""
        with connection.cursor() as cur:
            cur.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'eligibility_result'::regclass"
            )
            cons = {row[0] for row in cur.fetchall()}
            cur.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'eligibility_result'"
            )
            idxs = {row[0] for row in cur.fetchall()}

        self.assertIn("uq_profile_post", cons)
        self.assertIn("idx_elig_profile_verdict", idxs)
        self.assertIn("idx_elig_profile_status", idxs)
