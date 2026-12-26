"""Compare current PDF extraction against the retained, small labelled sample."""

import json
import os
from pathlib import Path
import re
import sys
from collections import Counter, defaultdict

import django

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from recruitment.ingestion.extractor import extract_posts  # noqa: E402
from recruitment.ingestion.pdf import extract_text  # noqa: E402


FIELDS = ("age_min", "age_max", "required_degree", "experience", "state_restriction")


def normalize(value):
    return " ".join(re.findall(r"\w+", value.casefold())) if isinstance(value, str) else value


def compare(expected, predictions):
    """Match unique normalized role names, report ambiguity and score labelled fields."""
    predicted_by_role = defaultdict(list)
    for predicted in predictions:
        predicted_by_role[normalize(predicted["post_name"])].append(predicted)
    expected_counts = Counter(normalize(role["post_name"]) for role in expected)
    fields = {field: Counter(correct=0, wrong=0, absent=0) for field in FIELDS}
    matched = 0
    for role in expected:
        name = normalize(role["post_name"])
        choices = predicted_by_role[name]
        match = choices[0] if len(choices) == expected_counts[name] == 1 else {}
        matched += bool(match)
        for field in FIELDS:
            label = role.get(field)
            actual = match.get(field)
            if label is None:
                continue
            outcome = "absent" if actual is None else (
                "correct" if normalize(label) == normalize(actual) else "wrong"
            )
            fields[field][outcome] += 1
    return {
        "labelled_roles": len(expected),
        "predicted_roles": len(predictions),
        "matched_roles": matched,
        "unmatched_labelled_roles": len(expected) - matched,
        "unmatched_predicted_roles": len(predictions) - matched,
        "labelled_fields": fields,
    }


def main():
    sample = json.loads((ROOT / "data/golden_set.json").read_text(encoding="utf-8"))
    evidence_root = (ROOT / "data/pdfs").resolve()
    reports = []
    for entry in sample:
        path = (ROOT / entry["pdf_file"]).resolve()
        if not path.is_relative_to(evidence_root) or path.suffix.lower() != ".pdf":
            raise ValueError("Unexpected PDF path in retained sample")
        predictions = [post.model_dump() for post in extract_posts(extract_text(path.read_bytes()))]
        reports.append({"notification_id": entry["notification_id"], **compare(
            entry["expected_posts"], predictions,
        )})
    print(json.dumps({
        "method": "Unique normalized role-name matching. Null labels are unscored.",
        "scope": "Small retained IBPS sample. Unmatched predictions can include unlabelled roles.",
        "notices": reports,
    }, indent=2))


if __name__ == "__main__":
    main()
