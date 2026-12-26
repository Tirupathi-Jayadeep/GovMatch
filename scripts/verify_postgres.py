"""Allocate a new PostgreSQL test database and retain it after regression checks."""

import os
import faulthandler
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection  # noqa: E402


def main():
    if os.environ.get("GOVMATCH_TEST_STACK_TIMEOUT"):
        faulthandler.dump_traceback_later(
            int(os.environ["GOVMATCH_TEST_STACK_TIMEOUT"]), repeat=True
        )
    name = "govmatch_verify_" + uuid.uuid4().hex
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name])
        if cursor.fetchone():
            raise RuntimeError("Refusing to reuse an existing database")
        cursor.execute("CREATE DATABASE " + connection.ops.quote_name(name))
    os.environ["GOVMATCH_FRESH_TEST_DB"] = name
    settings.DATABASES["default"]["TEST"]["NAME"] = name
    connection.settings_dict["TEST"]["NAME"] = name
    print("Allocated fresh verification database:", name, flush=True)
    call_command(
        "test",
        *sys.argv[1:],
        interactive=False,
        keepdb=True,
        testrunner="config.test_runner.PreservingPostgresRunner",
    )


if __name__ == "__main__":
    main()
