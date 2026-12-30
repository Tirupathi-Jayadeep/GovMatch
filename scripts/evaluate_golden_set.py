"""Score a reviewed, closed-world manifest against fresh PDF predictions."""
import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

FIELDS = {"age_min", "age_max", "required_degree", "required_branch", "experience",
          "min_percentage", "vacancies", "gender_restriction", "state_restriction"}


def key(row):
    name = " ".join(row["post_name"].casefold().split())
    if not name:
        raise ValueError("Empty post name")
    return name


def score(expected, predicted, fields):
    """Each wrong value counts as both a missed fact and an extra prediction."""
    if not isinstance(fields, list) or not fields or set(fields) - FIELDS or len(fields) != len(set(fields)):
        raise ValueError("Provide a unique list of supported fields")
    if len({key(row) for row in expected}) != len(expected):
        raise ValueError("Ambiguous role identity. Disambiguate titles before scoring.")
    counts = {}
    for field in ["posts", *fields]:
        def facts(rows, strict):
            result = Counter()
            for row in rows:
                name = key(row)
                if field == "posts":
                    result[name] += 1
                    continue
                value = row[field] if strict else row.get(field)
                if value is not None:
                    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                        raise ValueError("Invalid label or prediction")
                    result[name, value] += 1
            return result

        gold, actual = facts(expected, True), facts(predicted, False)
        counts[field] = Counter(tp=(gold & actual).total(), fp=(actual - gold).total(),
                                fn=(gold - actual).total())
    return counts


def metrics(c):
    t, f, n = c["tp"], c["fp"], c["fn"]
    return dict(tp=t, fp=f, fn=n, precision=t/(t+f) if t+f else None,
                recall=t/(t+n) if t+n else None,
                f1=2*t/(2*t+f+n) if 2*t+f+n else None)


def evaluate(records, root, predict):
    if not records or not isinstance(records, list):
        raise ValueError("No evaluation records")
    totals, seen, families = {}, set(), {}
    exposed = set()
    for name in ("development.csv", "probes.csv", "intakes.csv", "field_round.csv"):
        with (ROOT / "research/notification_benchmark" / name).open(encoding="utf8") as stream:
            exposed.update(record["sha256"] for record in csv.DictReader(stream))
    for row in records:
        reviewers = row.get("reviewers", [])
        if (row.get("approved") is not True or not isinstance(reviewers, list)
                or len({r.strip().casefold() for r in reviewers if isinstance(r, str) and r.strip()}) < 2
                or row.get("split") not in ("development", "holdout") or not row.get("family")):
            raise ValueError("Unverified labels or missing split/family. No score released.")
        if row.get("category") not in ("UPSC", "SSC", "Railway", "Banking", "State"):
            raise ValueError("Unsupported category")
        family = " ".join(row["family"].casefold().split())
        if not family or families.setdefault(family, row["split"]) != row["split"]:
            raise ValueError("Recruitment family crosses splits")
        path = (root / row["pdf_file"]).resolve()
        if not path.is_relative_to(root) or path.stat().st_size > 50 * 1024**2:
            raise ValueError("Invalid PDF path or size")
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != row["sha256"] or digest in seen:
            raise ValueError("Duplicate or mismatched source")
        if row["split"] == "holdout" and digest in exposed:
            raise ValueError("Known development document cannot enter holdout")
        if row["split"] == "holdout" and path.is_relative_to(ROOT) and path.relative_to(ROOT).parts[0] in (
            "data", "logs", "research"
        ):
            raise ValueError("Keep development archives separate from blinded holdout files")
        seen.add(digest)
        if not isinstance(row["expected_posts"], list):
            raise ValueError("Expected a complete list of posts")
        result = score(row["expected_posts"], predict(content), row["fields"])
        for group in ("all", row["category"]):
            bucket = totals.setdefault((row["split"], group), {})
            for field, count in result.items():
                bucket.setdefault(field, Counter()).update(count)
    return {f"{split}/{category}": {k: metrics(v) for k, v in values.items()}
            for (split, category), values in totals.items()}


def predict_generic(content):
    from recruitment.ingestion.extractor import extract_scoped_posts
    from recruitment.ingestion.pdf import extract_text

    return [p.model_dump() for p in extract_scoped_posts(extract_text(content))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline", choices=("generic", "hybrid", "hybrid-ocr"), default="generic")
    parser.add_argument("manifest", type=Path, nargs="?", default=ROOT / "data/golden_set.json")
    args = parser.parse_args()
    try:
        predict = predict_generic
        if args.pipeline != "generic":
            import django
            django.setup()
            from recruitment.ingestion.hybrid import analyze
            from recruitment.ingestion.ocr import recognize

            def predict(content):
                result = analyze(content, ocr=recognize if args.pipeline == "hybrid-ocr" else None)
                if any(issue == "ocr_failed" for _, issue in result["issues"]):
                    raise ValueError("OCR engine failed. No score released.")
                if result["draft"] and "boards" in result["draft"]:
                    raise ValueError("Use the railway roster verifier for allocation matrices.")
                return (result["draft"] or {}).get("posts", [])
        report = evaluate(json.loads(args.manifest.read_text(encoding="utf-8")), ROOT, predict)
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"pipeline": args.pipeline, "results": report}, indent=2))
