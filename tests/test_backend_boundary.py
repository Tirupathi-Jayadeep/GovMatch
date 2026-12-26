"""Keep verification-only code outside Django's installation and startup paths."""

import ast
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import tomllib
import zipfile

import pytest

from scripts.package_release import REQUIRED_FILES, inspect_release, is_file_forbidden
from scripts.verify_legacy_integrity import VERSIONED, check_versioned

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
FORBIDDEN = {"fastapi", "fastapi-cli", "starlette", "apscheduler", "aiosqlite",
             "jinja2", "python-multipart", "sqlmodel", "sqlalchemy", "alembic"}


def names(requirements):
    return {re.split(r"[^a-z0-9-]", line.lower().replace("_", "-"), maxsplit=1)[0]
            for line in requirements}


def test_dependency_and_package_boundaries():
    project = PROJECT["project"]
    runtime = names(project["dependencies"])
    assert "django" in runtime and not runtime & FORBIDDEN
    extras = project["optional-dependencies"]
    for group, requirements in extras.items():
        allowed = {"verification": {"sqlmodel"}, "legacy-migration": {"alembic"}}.get(group, set())
        assert names(requirements) & FORBIDDEN == allowed
    include = PROJECT["tool"]["setuptools"]["packages"]["find"]["include"]
    assert not any(fnmatchcase(path, pattern) for pattern in include
                   for path in ("app", "app.security", "app.engine", "app.models"))
    for package in ("accounts", "config", "recruitment", "eligibility", "notifications"):
        assert any(fnmatchcase(package, pattern) for pattern in include)
    for target in project.get("scripts", {}).values():
        assert target.partition(":")[0].split(".")[0] not in {"app", "fastapi", "starlette"}


def test_no_runtime_import_or_legacy_web_entrypoint():
    paths = [ROOT / "manage.py"]
    for directory in ("accounts", "config", "eligibility", "recruitment", "notifications", "scripts"):
        paths.extend((ROOT / directory).rglob("*.py"))
    blocked = {name.replace("-", "_") for name in FORBIDDEN} | {"app"}
    for path in paths:
        if path.name.startswith("test") or path == ROOT / "eligibility/parity.py":
            continue
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                modules = [node.module]
            else:
                continue
            assert not {m.split(".")[0] for m in modules} & blocked, (path, modules)
    manifest = json.loads((ROOT / "docs/django-phase7.5-integrity.json").read_bytes())
    retained = {k for k in manifest["files"] if k.startswith("app/")} | {"app/__init__.py"}
    assert {p.relative_to(ROOT).as_posix() for p in (ROOT / "app").rglob("*.py")} == {
        k for k in retained if k.endswith(".py")
    }
    for path in (*manifest["deleted"], *manifest["archived"]):
        assert not (ROOT / path).exists(), path
        assert is_file_forbidden(path), path
    for path in manifest["archived"]:
        assert not is_file_forbidden(f"docs/legacy-reference/{path}.txt")


@pytest.mark.parametrize("member", [
    "app/main.py", "App/Routers/alerts.py", "app/__main__.py", "app/seed.py",
    "app/templates/old.html", "app/static/style.css", "app/ingestion/runner.py",
    "app/ingestion/scrapers/base.py", "govmatch.egg-info/requires.txt",
    "app/schemas/notification.py", "tests/test_routes.py",
])
def test_archive_rejects_retired_code_and_generated_metadata(tmp_path, member):
    assert is_file_forbidden(member)
    target = tmp_path / "unexpected.zip"
    with zipfile.ZipFile(target, "w") as archive:
        for required in REQUIRED_FILES | {member}:
            archive.writestr(required, b"")
    with pytest.raises(ValueError, match="prohibited"):
        inspect_release(target)


def test_changed_working_files_cannot_fall_back_to_historical_hashes():
    pins = json.loads((ROOT / "scripts/integrity/working_versions.json").read_bytes())
    for name in VERSIONED:
        with pytest.raises(ValueError, match="Working version changed"):
            check_versioned(name, (ROOT / name).read_bytes() + b"changed", pins, False)
