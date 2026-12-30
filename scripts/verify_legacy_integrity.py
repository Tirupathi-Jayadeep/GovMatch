"""Verify frozen migration/oracle evidence without opening the SQLite database."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSIONED = frozenset({
    "docs/django-ingestion-operations.md", "eligibility/evaluator.py",
    "scripts/evaluate_golden_set.py",
    "eligibility/parity.py", "scripts/evaluate_eligibility_parity.py",
})


def check_versioned(name, content, pins, require_private):
    """Check the working version and return the original for the unchanged manifest."""
    if not require_private:
        content = content.replace(b"\r\n", b"\n")
    if hashlib.sha256(content).hexdigest() != pins[name]["sha256" if require_private else "portable"]:
        raise ValueError(f"Working version changed: {name}")
    return (ROOT / "scripts/integrity/phase7_5" / (name + ".txt")).read_bytes()


def verify(*, require_private=False):
    manifest = json.loads(
        (ROOT / "docs/django-phase7.5-integrity.json").read_text(encoding="utf-8")
    )
    pins = json.loads((ROOT / "scripts/integrity/working_versions.json").read_bytes())
    if pins.keys() != VERSIONED or not VERSIONED <= manifest["files"].keys():
        raise ValueError("Unexpected versioned integrity inventory")
    if require_private:
        expected = {n for n in manifest["files"] if n.startswith("data/pdfs/")}
        actual = {
            p.relative_to(ROOT).as_posix() for p in (ROOT / "data/pdfs").rglob("*") if p.is_file()
        }
        if actual != expected:
            raise ValueError("Protected PDF directory membership changed")
    checked, unavailable = 0, []
    for name, digest in manifest["files"].items():
        path = ROOT / name
        if not path.exists() and (name == "govmatch.db" or name.startswith("data/pdfs/")):
            if require_private:
                raise ValueError(f"Missing protected artifact: {name}")
            unavailable.append(name)
            continue
        content = path.read_bytes()
        if name in VERSIONED:
            content = check_versioned(name, content, pins, require_private)
        if not require_private and name in manifest["portable_text_files"]:
            content = content.replace(b"\r\n", b"\n")
            digest = manifest["portable_text_files"][name]
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"Protected artifact changed: {name}")
        checked += 1
    for name, digest in manifest["archived"].items():
        path = ROOT / "docs/legacy-reference" / (name + ".txt")
        content = path.read_bytes()
        if not require_private:
            content = content.replace(b"\r\n", b"\n")
            digest = manifest["portable_archived"][name]
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"Archived behavior changed: {name}")
        checked += 1
    return {"verified": checked, "working_versions_verified": len(pins),
            "private_artifacts_unavailable": len(unavailable)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-private", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(require_private=args.require_private), indent=2))
