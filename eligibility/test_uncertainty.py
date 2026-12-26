"""Adversarial examples against the public, database-free evaluator."""

from dataclasses import replace
from datetime import date
from unittest import TestCase

from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput


class UncertainEvidenceTests(TestCase):
    today = date(2026, 7, 1)
    profile = ProfileInput(
        dob=date(2001, 1, 1),
        category="SC",
        degree="B.Com",
        branch="Commerce",
        percentage=56,
        gender="Male",
        state="Kerala",
        experience="2 years",
    )
    post = PostInput(
        notification=NotificationInput(today, today),
        age_min=18,
        age_max=30,
        confidence="high",
        required_degree="Bachelor",
    )

    def evaluate(self, candidate=None, **changes):
        return Evaluator().evaluate(
            candidate or self.profile, replace(self.post, **changes), today=self.today
        )

    def test_unsupported_or_contradictory_conditions_need_verification(self):
        self.assertEqual(self.evaluate().verdict, "eligible")
        for fields in (
            {"required_degree": "B.Sc"},
            {"required_degree": "B.Tech in Computer Science / IT / Electronics"},
            {
                "required_degree": "B.Com",
                "qualification_text": "B.Com with accounting certification",
            },
            {"required_degree": "Bachelor OR Master"},
            {"required_branch": "Any of Physics, Chemistry"},
            {"gender_restriction": "Male candidates not permitted"},
            {"state_restriction": "All except Kerala"},
            {"min_percentage": 60, "description": "Age relaxation only"},
            {"age_min": 31},
            {"age_min": None},
            {"experience": "0 years 9 months in accounting"},
            {"experience": "2 years or 6 months with diploma"},
            {"confidence": "low", "age_max": 20},
        ):
            with self.subTest(fields=fields):
                self.assertEqual(self.evaluate(**fields).verdict, "check")

    def test_experience_uses_the_whole_duration(self):
        for candidate, expected in (
            ("0 years 3 months", "not_eligible"),
            ("6 months", "eligible"),
            ("less than 1 year", "check"),
            ("unspecified", "check"),
            ("2020", "check"),
        ):
            with self.subTest(candidate=candidate):
                result = self.evaluate(
                    replace(self.profile, experience=candidate), experience="0 years 6 months"
                )
                self.assertEqual(result.verdict, expected)

    def test_age_concession_cannot_be_assumed(self):
        result = self.evaluate(replace(self.profile, dob=date(1993, 1, 1)))
        self.assertEqual(result.verdict, "check")
        self.assertIn("concession", result.reasons[0])

    def test_unverified_quotes_are_not_shown_as_verbatim(self):
        result = self.evaluate(source_clause="Unverified age rule")
        self.assertNotIn("Verbatim", result.quoted_clause)
        self.assertNotIn("Unverified", result.quoted_clause)
