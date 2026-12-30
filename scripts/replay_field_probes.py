"""Replay exposed, page-specific evidence checks without publication or database writes."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from urllib.parse import urlsplit

from benchmark_notifications import HOSTS, MANIFEST, fetch_missing, inventory, manifest
from recruitment.ingestion.extractor import scoped_evidence
from recruitment.ingestion.http import canonical_url
from recruitment.ingestion.pdf import extract_text


def replay(download=False, intakes=False, field_round=False):
    files = inventory()
    name, documents, checks_expected = ("intakes.csv", 7, 17) if intakes else ("probes.csv", 6, 9)
    if field_round:
        name, documents, checks_expected = "field_round.csv", 6, 16
    excluded = {r["sha256"] for r in manifest()}
    for other in ("probes.csv", "intakes.csv", "field_round.csv"):
        if other == name:
            continue
        with MANIFEST.with_name(other).open(encoding="utf8") as stream:
            excluded.update(r["sha256"] for r in csv.DictReader(stream))
    with MANIFEST.with_name(name).open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    keys = {(r["sha256"], r["page"], r["field"]) for r in rows}
    hashes = {r["sha256"] for r in rows}
    if (len(keys) != len(rows) or len(hashes) != documents or len(rows) != checks_expected
            or hashes.intersection(excluded)
            or {r["category"] for r in rows} != {"UPSC", "SSC", "State", "Banking", "Railway"}):
        raise ValueError("Probe coverage changed or overlaps the development benchmark")
    if any(urlsplit(canonical_url(r["official_url"])).hostname not in HOSTS for r in rows):
        raise ValueError("Unexpected probe host")
    if download:
        fetch_missing(rows, files)
    cache, checks = {}, []
    for row in rows:
        digest = row["sha256"]
        if digest not in cache:
            raw = files[digest].read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("Source changed")
            cache[digest] = scoped_evidence(extract_text(raw, preserve_pages=True).split("\f"))
        actual = []
        for fact in cache[digest]:
            if fact["field"] != row["field"] or fact["page"] != int(row["page"]):
                continue
            value = fact["value"]
            if row["field"] == "age_range":
                value = f"{value['minimum']}-{value['maximum']}"
            actual.append(str(value))
        status = "match" if actual == row["expected"].split("|") else "wrong" if actual else "missing"
        checks.append(dict(row, actual=actual, status=status))
    return {"independently_approved": False, "counts": Counter(c["status"] for c in checks), "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-missing", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--intakes", action="store_true")
    group.add_argument("--field-round", action="store_true")
    args = parser.parse_args()
    result = replay(args.fetch_missing, args.intakes, args.field_round)
    print(json.dumps(result, indent=2))
    if set(result["counts"]) != {"match"}:
        raise SystemExit(1)
