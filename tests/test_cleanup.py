"""Release safety and Django independence from the retired framework."""

from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

import pytest

from scripts.package_release import (
    REQUIRED_FILES,
    build_release_package,
    inspect_release,
    is_file_forbidden,
)
from scripts.verify_legacy_integrity import verify

ROOT = Path(__file__).resolve().parent.parent


def test_runtime_dependencies_match_requirements_and_exclude_legacy_frameworks():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = set((ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines())
    assert set(project["project"]["dependencies"]) == requirements
    assert "sqlmodel>=0.0.22" in project["project"]["optional-dependencies"]["verification"]


def test_django_runs_when_legacy_imports_are_unavailable():
    code = """
import importlib.abc, os, sys
class NoLegacy(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app', 'fastapi', 'starlette', 'sqlmodel',
                                      'sqlalchemy', 'alembic', 'apscheduler'}:
            raise ImportError('Legacy import blocked: ' + fullname)
sys.meta_path.insert(0, NoLegacy())
from dotenv import load_dotenv
load_dotenv('.env')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.core.management import call_command
call_command('check')
from config.asgi import application
from config.wsgi import application as wsgi_application
from recruitment.ingestion.runner import run_ingestion
from recruitment.ingestion.extractor import extract_posts
from django.test import Client
response = Client().get('/')
assert response.status_code == 200, response.status_code
health = Client().get('/health/')
assert health.status_code == 200, health.status_code
assert health.json()['database_vendor'] == 'postgresql'
listing = Client().get('/notifications/')
assert listing.status_code == 200, listing.status_code
assert extract_posts('') == []
assert not any(m.split('.')[0] in {'app', 'fastapi', 'sqlmodel'} for m in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        ".env.production",
        "govmatch.db",
        "data/pdfs/ssc/original.pdf",
        "data/django-recruitment-pdfs/private.pdf",
        "logs/ingestion.log",
        "app/__pycache__/oracle.pyc",
        ".venv/bin/python",
        "../secret",
        "/secret",
        "C:/secret",
        "..\\secret",
        "nested/key.pem",
    ],
)
def test_packaging_rejects_secrets_private_evidence_and_unsafe_paths(name):
    assert is_file_forbidden(name)


def test_source_release_contains_django_assets_oracles_and_no_private_artifacts(tmp_path):
    target = tmp_path / "release.zip"
    assert build_release_package(target)
    assert inspect_release(target) > len(REQUIRED_FILES)
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        assert REQUIRED_FILES <= names
        assert not any(
            n.startswith(("app/routers/", "app/templates/", "app/static/")) for n in names
        )
        assert "app/main.py" not in names
        assert "docs/legacy-reference/app/routers/alerts.py.txt" in names


def test_inspection_rejects_missing_application_files(tmp_path):
    target = tmp_path / "incomplete.zip"
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("README.md", "incomplete")
    with pytest.raises(ValueError):
        inspect_release(target)


def test_frozen_reference_and_migration_evidence_unchanged():
    assert verify()["verified"] > 0
