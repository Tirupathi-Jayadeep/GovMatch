"""Deployment configuration, privacy, release and bounded-query regression tests."""

import importlib.util
import json
import logging
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import DatabaseError, connection
from django.test import SimpleTestCase, TestCase, override_settings

from config.logging import PrivateExceptionReporterFilter, PrivateFormatter
from config.test_runner import delete_flush
from scripts import package_release


def production_settings(**changes):
    environment = {
        "ENVIRONMENT": "production",
        "DJANGO_DEBUG": "false",
        "ALLOWED_HOSTS": "govmatch.example.invalid",
        "DJANGO_SECRET_KEY": "synthetic-config-check-only-mixed-characters-9876543210-ABCxyz",
        "SMTP_HOST": "smtp.example.invalid",
        "SMTP_USE_TLS": "true",
        "SMTP_USE_SSL": "false",
        "DJANGO_TRUST_PROXY_HEADERS": "false",
        "DB_SSLMODE": "require",
        "CSRF_TRUSTED_ORIGINS": "https://govmatch.example.invalid",
        "RECRUITMENT_PDF_ROOT": str(settings.BASE_DIR / "data/django-recruitment-pdfs"),
    } | changes
    with patch.dict(os.environ, {name: value for name, value in environment.items() if value is not None}):
        for name, value in environment.items():
            if value is None:
                os.environ.pop(name, None)
        spec = importlib.util.spec_from_file_location(
            "phase9_settings_probe", settings.BASE_DIR / "config/settings.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class ProductionConfigurationTests(SimpleTestCase):
    def test_supported_django_security_patch_is_installed(self):
        import django

        self.assertEqual(django.VERSION[:2], (5, 2))
        self.assertGreaterEqual(django.VERSION[:3], (5, 2, 20))

    def test_production_rejects_debug_wildcards_missing_hosts_and_weak_secret(self):
        for changes in (
            {"DJANGO_DEBUG": "true"},
            {"DJANGO_DEBUG": "maybe"},
            {"ALLOWED_HOSTS": "*"},
            {"ALLOWED_HOSTS": ""},
            {"DJANGO_SECRET_KEY": "weak"},
        ):
            with (
                self.subTest(changes=changes),
                self.assertRaises((ImproperlyConfigured, RuntimeError)),
            ):
                production_settings(**changes)

    def test_tls_origin_smtp_and_private_storage_fail_closed(self):
        for changes in (
            {"CSRF_TRUSTED_ORIGINS": "http://govmatch.example.invalid"},
            {"CSRF_TRUSTED_ORIGINS": "https://trusted.invalid/path"},
            {"SMTP_HOST": ""},
            {"SMTP_USE_TLS": "false", "SMTP_USE_SSL": "false"},
            {"SMTP_USE_TLS": "true", "SMTP_USE_SSL": "true"},
            {"RECRUITMENT_PDF_ROOT": str(settings.STATIC_ROOT / "private")},
            {"DB_HOST": "remote.example.invalid", "DB_SSLMODE": "disable"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ImproperlyConfigured):
                production_settings(**changes)

    def test_secure_defaults_and_proxy_trust_are_explicit(self):
        module = production_settings()
        self.assertFalse(module.DEBUG)
        self.assertTrue(module.SESSION_COOKIE_SECURE)
        self.assertTrue(module.CSRF_COOKIE_SECURE)
        self.assertTrue(module.SECURE_SSL_REDIRECT)
        self.assertGreater(module.SECURE_HSTS_SECONDS, 0)
        self.assertFalse(hasattr(module, "SECURE_PROXY_SSL_HEADER"))
        self.assertEqual(
            production_settings(DJANGO_TRUST_PROXY_HEADERS="true").SECURE_PROXY_SSL_HEADER,
            ("HTTP_X_FORWARDED_PROTO", "https"),
        )
        self.assertIn("CompressedManifest", module.STORAGES["staticfiles"]["BACKEND"])

    def test_production_defaults_to_ephemeral_connections_and_db_hostname_verification(self):
        with patch("dotenv.load_dotenv"):
            module = production_settings(
                DB_HOST="remote.example.invalid", DB_NAME="fixture", DB_USER="fixture",
                DB_PASSWORD="fixture", DB_SSLMODE=None, DB_CONN_MAX_AGE=None,
            )
        self.assertEqual(module.DATABASES["default"]["CONN_MAX_AGE"], 0)
        self.assertEqual(module.DATABASES["default"]["OPTIONS"]["sslmode"], "verify-full")
    def test_private_formatter_removes_request_query_and_exception_values(self):
        record = logging.LogRecord(
            "django.request",
            logging.ERROR,
            "",
            0,
            "GET /?token=secret-token alice@example.invalid",
            (),
            None,
        )
        try:
            raise DatabaseError("password=super-secret-db-value")
        except DatabaseError:
            import sys

            record.exc_info = sys.exc_info()
        formatted = PrivateFormatter().format(record)
        self.assertNotIn("secret", formatted)
        self.assertNotIn("alice", formatted)
        self.assertEqual(json.loads(formatted)["error_type"], "DatabaseError")

    def test_exception_reporter_cleanses_all_post_values_and_query_metadata(self):
        from django.test import RequestFactory

        request = RequestFactory().post(
            "/?token=secret",
            {"custom_private_field": "secret"},
            HTTP_REFERER="https://host/?token=secret",
        )
        reporter = PrivateExceptionReporterFilter()
        self.assertNotIn("secret", str(reporter.get_post_parameters(request)))
        self.assertNotIn("secret", str(reporter.get_safe_request_meta(request)))

    def test_packager_rejects_case_variants_and_preserves_destination_on_failure(self):
        for path in (
            "config/.ENV",
            "config/.Env.production",
            "STATICFILES/private.txt",
            "Data/PDFS/file.txt",
            "config/__PYCACHE__/data.txt",
        ):
            self.assertTrue(package_release.is_file_forbidden(path), path)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "release.zip"
            target.write_bytes(b"existing-release")
            with patch.object(
                package_release,
                "inspect_release",
                side_effect=ValueError("synthetic inspection failure"),
            ):
                with self.assertRaises(ValueError):
                    package_release.build_release_package(target)
            self.assertEqual(target.read_bytes(), b"existing-release")
            protected = Path(directory) / "database.db"
            protected.write_bytes(b"existing-db")
            with self.assertRaises(ValueError):
                package_release.build_release_package(protected)
            self.assertEqual(protected.read_bytes(), b"existing-db")

    def test_flush_refuses_non_verification_database(self):
        with patch.dict(os.environ, {"GOVMATCH_FRESH_TEST_DB": "not-a-fresh-database"}):
            with self.assertRaises(RuntimeError):
                delete_flush(connection.ops, None, ["accounts_user"])

    def test_allocator_refuses_existing_database(self):
        from scripts.verify_postgres import main

        with patch("scripts.verify_postgres.connection") as mocked:
            cursor = mocked.cursor.return_value.__enter__.return_value
            cursor.fetchone.return_value = (1,)
            with self.assertRaises(RuntimeError):
                main()
            self.assertEqual(cursor.execute.call_count, 1)
            self.assertTrue(cursor.execute.call_args.args[0].startswith("SELECT"))

    def test_collected_manifest_and_whitenoise_serve_versioned_css(self):
        from django.contrib.staticfiles.storage import staticfiles_storage
        from whitenoise.middleware import WhiteNoiseMiddleware
        from django.http import HttpResponse
        from django.test import RequestFactory

        with tempfile.TemporaryDirectory() as directory:
            with override_settings(
                STATIC_ROOT=directory,
                DEBUG=False,
                STORAGES={
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {
                        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    },
                },
            ):
                call_command("collectstatic", interactive=False, verbosity=0)
                url = staticfiles_storage.url("candidate.css")
                self.assertNotEqual(url, "/static/candidate.css")
                handler = WhiteNoiseMiddleware(lambda request: HttpResponse(status=404))
                response = handler(RequestFactory().get(url))
                self.assertEqual(response.status_code, 200)
                self.assertIn("immutable", response["Cache-Control"])
                response.close()


class ProductionHealthTests(TestCase):
    def test_runner_blocks_destructive_sql_before_it_reaches_postgresql(self):
        from accounts.models import User

        user = User.objects.create_user(email="survives-guard@example.invalid")
        for sql in ('TRUNCATE "accounts_user"', 'DROP DATABASE "not_allowed"'):
            with self.assertRaisesRegex(RuntimeError, "Destructive"):
                with connection.cursor() as cursor:
                    cursor.execute(sql)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_HSTS_SECONDS=3600)
    def test_https_redirect_and_hsts_header(self):
        self.assertEqual(self.client.get("/auth/login").status_code, 301)
        response = self.client.get("/auth/login", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("max-age=3600", response["Strict-Transport-Security"])

    def test_valid_csrf_token_does_not_allow_untrusted_origin(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.get("/auth/login", secure=True)
        csrf = client.cookies["csrftoken"].value
        response = client.post(
            "/auth/login",
            {"csrfmiddlewaretoken": csrf, "email": "unknown@example.invalid", "password": "wrong"},
            secure=True,
            HTTP_ORIGIN="https://attacker.invalid",
        )
        self.assertEqual(response.status_code, 403)

    @override_settings(ENVIRONMENT="production")
    def test_health_hides_vendor_version_and_home_hides_system_details(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})
        self.assertNotContains(self.client.get("/"), "Database Engine")

    @override_settings(ENVIRONMENT="production")
    def test_database_failure_is_safe_unavailable_response(self):
        with patch(
            "config.urls.connection.cursor", side_effect=DatabaseError("secret-internal-path")
        ):
            response = self.client.get("/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
