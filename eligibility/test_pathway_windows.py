from datetime import date
from io import StringIO

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase

from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.pathways import valid_pathways


class WindowTests(SimpleTestCase):
    def setUp(self):
        self.rules = {
            "reference": "Example clauses 1-3", "common": "Verify documents", "limits": {},
            "dob_windows": {"base": ["2001-01-02", "2008-01-01"],
                            "obc": ["1998-01-02", "2008-01-01"]},
            "domicile": ["Andhra Pradesh"], "qualification_cutoff": "2026-05-04",
            "routes": [
                {"label": "Engineering route", "degrees": ["BE", "BTech"],
                 "branches": ["Computing"], "years": 3},
                {"label": "Diploma route", "degrees": ["Diploma"], "years": 1},
            ],
        }

    def preview(self, dob, **kwargs):
        post = PostInput(notification=NotificationInput(date(2026, 1, 1), date(2026, 5, 4)),
                         confidence="high", pathways=self.rules)
        result = Evaluator().evaluate(ProfileInput(dob=date.fromisoformat(dob), **kwargs),
                                      post, today=date(2026, 3, 1))
        self.assertEqual(result.verdict, "check")
        return {check.criterion: check.reason for check in result.checks}

    def test_inclusive_windows_no_stacking_or_implicit_concession(self):
        for dob in ("2001-01-02", "2008-01-01"):
            self.assertIn("(within)", self.preview(dob)["age"])
        for dob in ("2001-01-01", "2008-01-02"):
            self.assertIn("(outside)", self.preview(dob)["age"])
        note = self.preview("1998-01-02", category="OBC", pwd=True)["age"]
        self.assertIn("(outside)", note)
        self.assertIn("(within)", note)
        self.assertIn("separate evidence", note)
        self.assertNotIn("(within)", self.preview("1998-01-01", category="OBC")["age"])
        self.assertNotIn("OBC", self.preview("1998-01-02", category="SC")["age"])

    def test_never_mix_alternatives_or_assume_domicile(self):
        notes = self.preview("2002-01-01", degree="BTech", branch="computing",
                             experience="2 years", state="Andhra Pradesh")
        self.assertIn("label matches", notes["alternative 1"])
        self.assertIn("falls short", notes["alternative 1"])
        self.assertIn("no exact label", notes["alternative 2"])
        self.assertIn("duration sufficient", notes["alternative 2"])
        self.assertIn("cannot establish domicile", notes["domicile"])
        self.assertIn("2026-05-04", notes["qualification cutoff"])

    def test_invalid_evidence(self):
        for overrides in [
            {"dob_windows": {"base": ["2001-02-29", "2008-01-01"]}},
            {"dob_windows": {"base": ["2001-01-02", "2001-01-01"]}},
            {"limits": {"obc": 28}}, {"domicile": []}, {"qualification_cutoff": True},
            {"routes": [{"label": "Unknown", "degrees": [""]}]},
        ]:
            self.assertFalse(valid_pathways(self.rules | overrides))

    def test_degree_variants_are_whole_labels_and_never_equivalence(self):
        route = self.rules["routes"][0]
        for canonical, variant in [
            ("BTech", "B.Tech."), ("BTech", "b. TECH"), ("BE", "B.E."),
            ("ME", "M. E."), ("MTech", "M.Tech"), ("BSc", "B.Sc."),
            ("MSc", "M. Sc"), ("MCA", "M.C.A."), ("BCA", "B.C.A."),
            ("LLM", "LL.M."), ("LLB", "L.L.B"),
        ]:
            route["degrees"] = [canonical]
            note = self.preview("2001-05-01", degree=variant)["alternative 1"]
            self.assertIn(f"{canonical} (label matches)", note)
        route["degrees"] = ["BTech", "BE"]
        for ambiguous in ("B.Tech/BE", "B.Tech (Hons)", "B.Tech CSE", "B.Tech or equivalent",
                          "B.E./M.E.", "B.Ed", "MBA", "B..Tech", "B-T-e-c-h", "M.Tech"):
            note = self.preview("2001-05-01", degree=ambiguous)["alternative 1"]
            self.assertIn("no exact label", note)

    def test_pinned_historical_examples(self):
        from recruitment.ingestion.ssc_evidence import load_index

        try:
            load_index()
        except (FileNotFoundError, ModuleNotFoundError):
            self.skipTest("Research evidence unavailable in archive")
        for code, durations in [("SR10226", (2, 3)), ("SR10326", (1, None))]:
            output = StringIO()
            call_command("preview_ssc_routes", code, "--experience", "2 years", stdout=output)
            text = output.getvalue()
            self.assertIn("Historical evidence only", text)
            self.assertIn("2026-05-04", text)
            alternatives = [s for s in text.splitlines() if s.startswith("alternative")]
            self.assertEqual(len(alternatives), 2)
            for note, years in zip(alternatives, durations):
                if years:
                    self.assertIn(f"Requires {years} year", note)
                else:
                    self.assertNotIn("Requires", note)
        with self.assertRaisesRegex(CommandError, "cancelled"):
            call_command("preview_ssc_routes", "KK13526")
