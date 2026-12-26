from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from accounts.models import Profile, User
from eligibility.experience import compare_service
from eligibility.services import input_fingerprint
from recruitment.ingestion.apcrda import professional_scope
from recruitment.models import Notification, Post, Source
from recruitment.test_ingestion import IngestionFixtures, document
from recruitment.test_contracts import TECH
from recruitment.ingestion.pdf import extract_text
from recruitment.ingestion.apcrda import extract_contracts


class ExperienceTests(TestCase):
    def test_current_age_is_context_only_when_cutoff_unknown(self):
        from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput

        profile = ProfileInput(dob=date(1995, 2, 1), category="General")
        rules = {"routes": [{"label": "Professional work"}], "common": "Degree",
                 "reference": "Page 1", "limits": {}}
        for cutoff, expected in [(None, "Current age 31 on 2026-12-23 is above"),
                                 (date(2026, 1, 31), "Age 30 on 2026-01-31 is within")]:
            notice = NotificationInput(age_cutoff_date=cutoff, last_date=date(2026, 12, 28))
            post = PostInput(notification=notice, confidence="high", pathways=rules, age_max=30)
            result = Evaluator().evaluate(profile, post, today=date(2026, 12, 23))
            self.assertEqual(result.verdict, "check")
            self.assertIn(expected, result.checks[0].reason)
            self.assertIsNone(result.checks[0].passed)
            self.assertEqual("official age cutoff is unknown" in result.checks[0].reason,
                             cutoff is None)

    def test_completed_day_and_distinct_experience_cutoff(self):
        from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
        from eligibility.pathways import valid_pathways

        work = dict(start="2025-01-01", end=None, area="data", kind="professional")
        profile = ProfileInput(dob=date(1997, 1, 1), work_history=[work], experience="15 years")
        route = {"years": 1, "label": "Data engineering", "scope": {"area": "data"}}
        rules = {"routes": [route], "common": "Degree", "reference": "Page 1", "limits": {},
                 "qualification_cutoff": "2025-05-01"}
        notice = NotificationInput(age_cutoff_date=date(2025, 6, 1), last_date=date(2026, 2, 1))
        post = PostInput(notification=notice, confidence="high", pathways=rules)

        def compare(day):
            result = Evaluator().evaluate(profile, post, today=day)
            self.assertEqual(result.verdict, "check")
            return next(c for c in result.checks if c.criterion == "experience")

        early = compare(date(2025, 12, 31))
        self.assertIs(early.service_met, False)
        self.assertIn("short by 1 month", early.reason)
        self.assertIn("2025-12-30", early.reason)
        self.assertIs(compare(date(2026, 1, 1)).service_met, True)
        rules["experience_cutoff"] = "2025-12-30"
        self.assertIs(compare(date(2026, 1, 1)).service_met, False)
        rules["experience_cutoff"] = "2025-12-31"
        self.assertIs(compare(date(2026, 1, 1)).service_met, True)
        work.update(start="2026-01-01")
        self.assertIn("0 complete months", compare(date(2026, 1, 5)).reason)
        work.update(start="1996-01-01")
        self.assertIsNone(compare(date(2026, 1, 5)).service_met)
        self.assertFalse(valid_pathways(rules | {"experience_cutoff": "2025-02-29"}))

    def test_nested_duty_cannot_be_replaced_by_total_time(self):
        route = {"years": 5, "scope": {"area": "testing", "duty": "automation", "duty_years": 2}}
        work = [
            dict(start="2019-01-01", end=None, area="testing", kind="professional"),
            dict(start="2024-01-02", end=None, area="automation", kind="professional"),
        ]
        met, notes = compare_service(work, route, date(2026, 1, 1))
        self.assertIs(met, False)
        self.assertIn("84 complete months", notes[0])
        self.assertIn("23 complete months", notes[1])
        self.assertTrue(compare_service(work, route, date(2026, 1, 2))[0])

    def test_intervals_and_nested_duties(self):
        route = {"years": 10, "scope": professional_scope(
            "Technology Officer",
            "software engineering, including at least 3 years as a tech lead or architect of production systems",
        )}
        def period(start, end, area, kind="professional"):
            return dict(start=start, end=end, area=area, kind=kind)

        history = [
            period("2020-01-01", "2024-12-31", "software"),
            period("2023-01-01", None, "lead"),
            period("2018-01-01", "2019-12-31", "data"),
            period("2017-01-01", "2017-12-31", "lead", "internship"),
        ]
        met, result = compare_service(history, route, date(2026, 1, 1))
        self.assertFalse(met)
        self.assertIn("72 complete months", result[0])
        self.assertIn("36 complete months", result[1])
        self.assertIn("omitted", result[2])
        route = {"years": 1, "scope": {"area": "professional", "no_interns": True}}
        met, results = compare_service(history, route, date(2026, 1, 1))
        self.assertTrue(met)
        self.assertIn("96 complete months", results[0])
        self.assertIn("excluded", results[1])
        self.assertIn("needs review", compare_service([{}], route, date.today())[1][0])

    def test_save_validate_remove(self):
        user = User.objects.create_user(email="periods@example.invalid", password=None)
        self.client.force_login(user)
        payload = {
            "dob": "1996-01-01", "work-TOTAL_FORMS": "1", "work-INITIAL_FORMS": "0",
            "work-0-start": "2020-02-01", "work-0-end": "",
            "work-0-kind": "professional", "work-0-area": "testing",
        }
        self.assertContains(self.client.get("/profiles/"), "work-0-start")
        self.assertEqual(self.client.post("/profiles/", payload).status_code, 302)
        profile = Profile.objects.get(user=user)
        self.assertIsNone(profile.work_history[0]["end"])
        post = Post(notification=Notification())
        original = input_fingerprint(profile, post)
        payload.update({"work-INITIAL_FORMS": "1", "work-0-end": "2018-01-01"})
        self.assertContains(self.client.post("/profiles/", payload), "cannot precede")
        profile.refresh_from_db()
        self.assertEqual(original, input_fingerprint(profile, post))
        payload["work-0-DELETE"] = "on"
        self.assertEqual(self.client.post("/profiles/", payload).status_code, 302)
        profile.refresh_from_db()
        self.assertEqual(profile.work_history, [])
        self.assertNotEqual(original, input_fingerprint(profile, post))


class BackfillTests(IngestionFixtures):
    def test_dry_run_and_idempotent_apply(self):
        import hashlib
        from recruitment.ingestion.pdf import store_pdf

        source = Source.objects.create(name="APCRDA", code="APCRDA")
        content = document(TECH.replace("in industry", "of professional experience"))
        notice = Notification.objects.create(
            source=source, raw_text=extract_text(content), ingested_by="scraper",
            pdf_path=store_pdf(content), content_hash=hashlib.sha256(content).hexdigest(),
        )
        for post in extract_contracts(notice):
            post.pathways["routes"][0].pop("scope", None)
            post.save()
        for apply, count in [(False, 1), (True, 1), (True, 0)]:
            output = StringIO()
            call_command("refresh_apcrda_scopes", apply=apply, stdout=output)
            self.assertIn(f"{count} pending", output.getvalue())
        post = notice.posts.get(post_name="Junior Full Stack Engineer")
        self.assertEqual(post.pathways["routes"][0]["scope"]["area"], "professional")
        self.assertTrue(post.needs_review)
