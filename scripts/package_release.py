#!/usr/bin/env python3
"""Build/inspect the Django source ZIP; never package private recruitment evidence."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sys
import tempfile
import zipfile

ROOT_DIR = Path(__file__).resolve().parent.parent
INCLUDE_DIRS = (
    "accounts",
    "config",
    "recruitment",
    "eligibility",
    "notifications",
    "templates",
    "static",
    "app",
    "docs",
    "tests",
    "scripts",
    ".github",
)
INCLUDE_FILES = (
    "manage.py",
    "requirements.txt",
    "requirements-test.txt",
    "requirements-extraction.txt",
    "research/notification_benchmark/development.csv",
    "research/notification_benchmark/probes.csv",
    "research/notification_benchmark/intakes.csv",
    "research/notification_benchmark/field_round.csv",
    "pyproject.toml",
    "alembic.ini",
    "README.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "DESIGN_GUIDELINES.md",
    ".env.example",
    ".gitignore",
    "EXTRACTION_EVALUATION.md",
    "PROJECT_REMEDIATION_REPORT.md",
    "TEST_RESULTS.md",
    "SECURITY_AUDIT.md",
    "data/golden_set.json",
)
FORBIDDEN_PATTERNS = {
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "__pycache__",
    ".DS_Store",
    "Thumbs.db",
    "logs",
    "pdfs",
    "django-recruitment-pdfs",
    "staticfiles",
    "dist",
    "build",
    "private-migration-data",
}
FORBIDDEN_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".tmp",
    ".pdf",
    ".pem",
    ".key",
    ".zip",
}
REQUIRED_FILES = {
    "eligibility/dashboard.py",
    "eligibility/tracking.py",
    "notifications/services.py",
    "notifications/management/commands/process_alerts.py",
    "notifications/management/commands/process_reminders.py",
    "templates/eligibility/dashboard.html",
    "templates/eligibility/tracking.html",
    "templates/notifications/alerts.html",
    "static/candidate.css",
    "manage.py",
    "config/settings.py",
    "config/asgi.py",
    "config/wsgi.py",
    "accounts/models.py",
    "recruitment/models.py",
    "eligibility/evaluator.py",
    "notifications/models.py",
    "templates/base.html",
    "static/style.css",
    "requirements.txt",
    "requirements-test.txt",
    "pyproject.toml",
    ".env.example",
    "data/golden_set.json",
    "scripts/evaluate_eligibility_parity.py",
    "eligibility/parity.py",
    "app/engine/eligibility.py",
    "app/ingestion/llm_extractor.py",
    "scripts/verify_legacy_integrity.py",
    "scripts/integrity/working_versions.json",
    "scripts/integrity/phase7_5/scripts/evaluate_golden_set.py.txt",
    "research/notification_benchmark/development.csv",
    "research/notification_benchmark/probes.csv",
    "research/notification_benchmark/intakes.csv",
    "research/notification_benchmark/field_round.csv",
    "docs/django-phase7.5-integrity.json",
    "scripts/integrity/phase7_5/docs/django-ingestion-operations.md.txt",
    "scripts/integrity/phase7_5/eligibility/evaluator.py.txt",
    "scripts/integrity/phase7_5/eligibility/parity.py.txt",
    "scripts/integrity/phase7_5/scripts/evaluate_eligibility_parity.py.txt",
    "recruitment/management/commands/run_ingestion.py",
}


def retired_paths():
    # Only the old executable locations are retired. Keep the archived text copies.
    manifest = json.loads((ROOT_DIR / "docs/django-phase7.5-integrity.json").read_bytes())
    return frozenset(
        path.casefold() for path in (*manifest["deleted"], *manifest["archived"], "app/__main__.py")
    )


RETIRED_FILES = retired_paths()
RETIRED_TREES = ("app/routers/", "app/templates/", "app/static/", "app/ingestion/scrapers/")


def is_file_forbidden(rel_path: str) -> bool:
    """Reject secrets, runtime data and unsafe archive paths on every platform."""
    if "\\" in rel_path or ":" in rel_path:
        return True
    path = PurePosixPath(rel_path)
    normalized = path.as_posix().casefold()
    if normalized in RETIRED_FILES or normalized.startswith(RETIRED_TREES):
        return True
    if path.is_absolute() or ".." in path.parts:
        return True
    for part in path.parts:
        if part.casefold().endswith((".egg-info", ".dist-info")):
            return True
        if part.casefold() in {name.casefold() for name in FORBIDDEN_PATTERNS}:
            return True
        if part.casefold().startswith(".env") and part != ".env.example":
            return True
    return path.suffix.lower() in FORBIDDEN_EXTENSIONS


def inspect_release(path: Path) -> int:
    """Check integrity, required application files, exclusions and duplicate names."""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if archive.testzip() is not None:
            raise ValueError("Corrupt release member")
        if len(names) != len(set(names)):
            raise ValueError("Duplicate release member")
        forbidden = [n for n in names if is_file_forbidden(n)]
        if forbidden or REQUIRED_FILES - set(names):
            raise ValueError("Release contains prohibited files or lacks required Django files")
        for info in archive.infolist():
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("Release contains symbolic link")
    return len(names)


def build_release_package(output_zip: Path) -> bool:
    """Create a source release usable with requirements.txt, not a wheel deployment."""
    if output_zip.suffix.lower() != ".zip":
        raise ValueError("Release destination must be a ZIP file")
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    paths = [ROOT_DIR / n for n in INCLUDE_FILES]
    for name in INCLUDE_DIRS:
        folder = ROOT_DIR / name
        if not folder.is_dir():
            raise ValueError(f"Missing release directory: {name}")
        for directory, dirs, files in os.walk(folder, followlinks=False):
            dirs[:] = [
                d
                for d in sorted(dirs)
                if not is_file_forbidden((Path(directory) / d).relative_to(ROOT_DIR).as_posix())
            ]
            if any((Path(directory) / d).is_symlink() for d in dirs):
                raise ValueError("Symbolic link in source directories")
            paths.extend(Path(directory) / f for f in sorted(files))
    with tempfile.TemporaryDirectory(dir=output_zip.parent) as staging:
        temporary = Path(staging) / "release.zip"
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in paths:
                rel = path.relative_to(ROOT_DIR).as_posix()
                if is_file_forbidden(rel):
                    continue
                if path.is_symlink() or not path.resolve().is_relative_to(ROOT_DIR.resolve()):
                    raise ValueError("Unsafe release source")
                archive.write(path, rel)
        count = inspect_release(temporary)
        os.replace(temporary, output_zip)
    digest = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    print(f"Verified Django source release: {count} files; SHA-256 {digest}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", type=Path, help="Inspect an existing Django source ZIP")
    args = parser.parse_args()
    if args.inspect:
        print(f"Verified release members: {inspect_release(args.inspect)}")
    else:
        build_release_package(ROOT_DIR / "dist" / "govmatch_release.zip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
