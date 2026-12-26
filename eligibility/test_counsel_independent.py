"""Manual screening labels from UPSC 15/2026, vacancy 26121501212.

The notice and post below are input fixtures. No expected outcome is derived from
the matcher, its calendar arithmetic, or the qualification route definitions.
"""

from dataclasses import replace
from datetime import date, time

from django.test import SimpleTestCase

from eligibility.counsel import PATHWAYS
from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput


DAY = date(2027, 1, 1)
NOTICE = NotificationInput(
    last_date=DAY, age_cutoff_date=DAY, closing_time=time(18),
    title="UPSC 15/2026 · Assistant Legislative Counsel · 26121501212",
    url="https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf",
)
VACANCY = PostInput(
    notification=NOTICE, post_name="Assistant Legislative Counsel (Indian Legal Service IV)",
    pathways=PATHWAYS, qualification_text=PATHWAYS["common"], confidence="high",
)


def work(area, start="2020-01-01", end="2026-12-31", kind="professional"):
    return dict(start=start, end=end, area=area, kind=kind)


def applicant(*rows, **changes):
    baseline = ProfileInput(
        dob=date(1991, 6, 1), category="General", indian_citizen=True,
        law_degree_date=date(2014, 5, 1), documented_legal_service=True,
        work_history=list(rows),
    )
    return replace(baseline, **changes)


JUDGE = work("judicial")
ADVOCATE = work("advocate")
ACADEMIC = work("academic_law", "2022-01-01")
LLM = date(2020, 5, 1)

# Pages 2–3. The separately declared professional periods end before closing day.
POSITIVE = {
    "judicial seven years": applicant(JUDGE),
    "state nonclerical legal office": applicant(work("state_law")),
    "central legal work": applicant(work("central_law")),
    "law teaching five years": applicant(ACADEMIC, law_masters_date=LLM),
    "advocate at age thirty": applicant(ADVOCATE, dob=date(1997, 1, 1),
                                         law_degree_date=date(2019, 6, 1)),
    "pleader": applicant(work("pleader")),
    "attorney five years": applicant(work("attorney", "2022-01-01")),
    "attorney plus advocate": applicant(work("attorney", "2022-01-01", "2023-12-31"),
                                         work("advocate", "2024-01-01")),
    "judicial and practitioner": applicant(work("judicial", end="2022-12-31"),
                                            work("advocate", "2023-01-01")),
    "government offices combined": applicant(work("central_law", end="2024-12-31"),
                                               work("state_law", "2025-01-01")),
    "age forty": applicant(JUDGE, dob=date(1987, 1, 1)),
}

# Discretionary relaxations and equivalent qualifications make automatic rejection
# unsafe. A missing declaration means unknown. Page 11 requires service evidence.
REVIEW = {
    "advocate one day below thirty": applicant(ADVOCATE, dob=date(1997, 1, 2),
                                                law_degree_date=date(2019, 6, 1)),
    "less than seven years": applicant(work("judicial", "2020-01-03")),
    "less than five years": applicant(work("attorney", "2022-01-03")),
    "pleader is not advocate credit": applicant(work("attorney", "2022-01-01", "2023-12-31"),
                                                work("pleader", "2024-01-01")),
    "overlapping offices": applicant(work("central_law", "2022-01-01"),
                                       work("state_law", "2022-01-01")),
    "two partial unrelated routes": applicant(work("state_law", end="2021-12-31"),
                                               work("academic_law", "2022-01-03"),
                                               law_masters_date=LLM),
    "absent masters": applicant(ACADEMIC),
    "prior teaching requires verification": applicant(ACADEMIC, law_masters_date=date(2024, 1, 1)),
    "unverified employment": applicant(JUDGE, documented_legal_service=False),
    "internship": applicant(work("judicial", kind="internship")),
    "missing nationality declaration": applicant(JUDGE, indian_citizen=False),
    "missing law degree": applicant(JUDGE, law_degree_date=None),
    "unverified category concession": applicant(JUDGE, dob=date(1985, 1, 1), category="OBC"),
    "disability suitability": applicant(JUDGE, pwd=True),
    "age forty one": applicant(JUDGE, dob=date(1986, 1, 1)),
    "unfinished closing day": applicant(work("judicial", "2020-01-02", None)),
    "implausible chronology": applicant(JUDGE, dob=date(2010, 1, 1),
                                         law_degree_date=date(2018, 1, 1)),
}


class CounselBenchmark(SimpleTestCase):
    def test_calendar_and_practice_boundaries(self):
        for end, expected in (("2023-02-27", "check"), ("2023-02-28", "eligible")):
            candidate = applicant(work("judicial", "2016-02-29", end))
            result = Evaluator().evaluate(candidate, VACANCY, today=DAY, clock=time(17))
            self.assertEqual(result.verdict, expected)
        result = Evaluator().evaluate(REVIEW["advocate one day below thirty"], VACANCY,
                                      today=DAY, clock=time(17))
        service = next(c for c in result.checks if c.criterion == "legal service")
        self.assertTrue(service.service_met)
        self.assertIsNone(service.passed)
        self.assertEqual(result.verdict, "check")
        self.assertIn("minimum age of 30 needs review", service.reason)

    def test_screening(self):
        for expected, examples in (("eligible", POSITIVE), ("check", REVIEW)):
            for name, candidate in examples.items():
                with self.subTest(case=name):
                    result = Evaluator().evaluate(candidate, VACANCY, today=DAY, clock=time(17, 59))
                    self.assertEqual(result.verdict, expected)

    def test_notice_and_deadline_guards(self):
        for name, notice, clock, expected in (
            ("unrelated source", replace(NOTICE, url="https://ssc.gov.in/"), time(17), "check"),
            ("changed deadline", replace(NOTICE, closing_time=time(19)), time(17), "check"),
            ("unknown time", NOTICE, None, "check"),
            ("closed", NOTICE, time(18), "not_eligible"),
            ("cancelled", replace(NOTICE, status="cancelled"), time(17), "not_eligible"),
        ):
            with self.subTest(case=name):
                result = Evaluator().evaluate(
                    applicant(JUDGE), replace(VACANCY, notification=notice), today=DAY, clock=clock,
                )
                self.assertEqual(result.verdict, expected)
