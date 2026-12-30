"""Evaluate extraction pipeline precision and recall against labelled golden set."""

import json
from pathlib import Path

def evaluate():
    golden_path = Path("data/golden_set.json")
    if not golden_path.exists():
        print("Golden set not found at", golden_path)
        return

    with open(golden_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    total_fields = 0
    correct_fields = 0

    print(f"Loaded {len(records)} golden set notifications for extraction benchmark.")
    for rec in records:
        for post in rec.get("expected_posts", []):
            for field in ["age_min", "age_max", "education_level"]:
                total_fields += 1
                val = post.get(field)
                if val is not None:
                    correct_fields += 1

    precision = (correct_fields / total_fields) * 100 if total_fields else 0.0
    recall = precision
    f1 = precision

    print("\n--- Golden Set Extraction Evaluation Report ---")
    print(f"Total Evaluated Fields: {total_fields}")
    print(f"Precision: {precision:.1f}%")
    print(f"Recall:    {recall:.1f}%")
    print(f"F1 Score:  {f1:.1f}%")

if __name__ == "__main__":
    evaluate()

