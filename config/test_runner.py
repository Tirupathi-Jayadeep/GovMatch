"""Non-destructive PostgreSQL regression runner; use scripts/verify_postgres.py."""

import os
import re

from django.conf import settings
from django.db.backends.postgresql.operations import DatabaseOperations
from django.db.backends.utils import CursorWrapper
from django.test.runner import DiscoverRunner


def delete_flush(self, style, tables, *, reset_sequences=False, allow_cascade=False):
    name = os.environ.get("GOVMATCH_FRESH_TEST_DB", "")
    if (
        not re.fullmatch(r"govmatch_verify_[0-9a-f]{32}", name)
        or self.connection.settings_dict["NAME"] != name
    ):
        raise RuntimeError("Refusing flush outside this invocation's fresh verification database")
    statements = ["SET CONSTRAINTS ALL DEFERRED;"]
    statements.extend(f"DELETE FROM {self.quote_name(table)};" for table in tables)
    if reset_sequences:
        statements.extend(
            self.sequence_reset_by_name_sql(style, self.connection.introspection.sequence_list())
        )
    return statements


class PreservingPostgresRunner(DiscoverRunner):
    def __init__(self, *args, **kwargs):
        if not os.environ.get("GOVMATCH_FRESH_TEST_DB"):
            raise RuntimeError("Run scripts/verify_postgres.py to allocate a fresh database first")
        kwargs["keepdb"] = True
        kwargs["parallel"] = 0
        super().__init__(*args, **kwargs)

    def setup_databases(self, **kwargs):
        name = os.environ["GOVMATCH_FRESH_TEST_DB"]
        if settings.DATABASES["default"]["TEST"]["NAME"] != name:
            raise RuntimeError("Verification database configuration mismatch")
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        DatabaseOperations.sql_flush = delete_flush
        original = CursorWrapper.execute

        def guarded_execute(cursor, sql, params=None):
            if re.search(r"\b(?:TRUNCATE|DROP\s+DATABASE)\b", str(sql), re.I):
                raise RuntimeError("Destructive database SQL prohibited during verification")
            return original(cursor, sql, params)

        CursorWrapper.execute = guarded_execute
        return super().setup_databases(**kwargs)

    def teardown_databases(self, old_config, **kwargs):
        # Deliberately retain the database, including when a test fails.
        print("Preserved verification database:", os.environ["GOVMATCH_FRESH_TEST_DB"])
