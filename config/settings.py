"""Django settings for GovMatch (PostgreSQL + Environment-Driven Config)."""

import os
from pathlib import Path

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured
from django.conf import global_settings

from config.environment import boolean, ingestion_sources, origins
from recruitment.core import REGISTRY

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
DEBUG = boolean("DJANGO_DEBUG", ENVIRONMENT != "production")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "DJANGO_SECRET_KEY environment variable is required. "
        "Configure it in .env based on .env.example."
    )

INSECURE_DJANGO_KEYS = {
    "replace-with-a-random-django-secret-key-at-least-50-chars",
    "changeme",
    "secret",
}
if ENVIRONMENT == "production" and (len(SECRET_KEY) < 32 or SECRET_KEY in INSECURE_DJANGO_KEYS):
    raise RuntimeError("DJANGO_SECRET_KEY must be a strong, non-default secret in production.")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
    if h.strip()
]
if ENVIRONMENT == "production":
    if DEBUG:
        raise ImproperlyConfigured("Production requires DJANGO_DEBUG=false.")
    if not os.getenv("ALLOWED_HOSTS") or not ALLOWED_HOSTS or any("*" in h for h in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Production requires explicit ALLOWED_HOSTS without wildcards.")
    if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
        raise ImproperlyConfigured("Production requires a strong secret of at least 50 characters.")

INSTALLED_APPS = [
    "config.apps.GovMatchAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # GovMatch domain apps
    "accounts.apps.AccountsConfig",
    "recruitment.apps.RecruitmentConfig",
    "eligibility.apps.EligibilityConfig",
    "notifications.apps.NotificationsConfig",
]

AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    *global_settings.PASSWORD_HASHERS,
    "accounts.hashers.GovMatchLegacyPasswordHasher",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.ActiveUserSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# PostgreSQL database configuration via environment variables (no SQLite, no hardcoded passwords)
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")

if not all([DB_NAME, DB_USER, DB_PASSWORD]):
    raise RuntimeError(
        "PostgreSQL configuration missing: DB_NAME, DB_USER, and DB_PASSWORD "
        "must be set in environment variables (.env)."
    )

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DB_NAME,
        "USER": DB_USER,
        "PASSWORD": DB_PASSWORD,
        "HOST": DB_HOST,
        "PORT": DB_PORT,
        "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "0" if ENVIRONMENT == "production" else "60")),
        "OPTIONS": {
            "connect_timeout": 10,
        },
        "TEST": {
            "NAME": os.getenv("DB_TEST_NAME", f"test_{DB_NAME}"),
        },
    }
}
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DB_IS_LOCAL = DB_HOST in {"localhost", "127.0.0.1", "::1"} or DB_HOST.startswith("/")
DB_SSLMODE = os.getenv(
    "DB_SSLMODE",
    ("require" if DB_IS_LOCAL else "verify-full") if ENVIRONMENT == "production" else "prefer",
)
if DB_SSLMODE not in {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}:
    raise ImproperlyConfigured("DB_SSLMODE is invalid.")
DATABASES["default"]["OPTIONS"]["sslmode"] = DB_SSLMODE
if os.getenv("DB_SSLROOTCERT"):
    DATABASES["default"]["OPTIONS"]["sslrootcert"] = os.environ["DB_SSLROOTCERT"]
if (
    ENVIRONMENT == "production"
    and DB_SSLMODE in {"disable", "allow", "prefer"}
    and not DB_IS_LOCAL
):
    raise ImproperlyConfigured("Remote production PostgreSQL requires encrypted DB_SSLMODE.")

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization & IST Timezone
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if ENVIRONMENT == "production"
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

# Private Django files only; never expose this directory through MEDIA_URL/static.
RECRUITMENT_PDF_ROOT = BASE_DIR / "data" / "django-recruitment-pdfs"
if os.getenv("RECRUITMENT_PDF_ROOT"):
    RECRUITMENT_PDF_ROOT = Path(os.environ["RECRUITMENT_PDF_ROOT"]).resolve()

if ENVIRONMENT == "production":
    private_root = RECRUITMENT_PDF_ROOT.resolve()
    public_roots = [STATIC_ROOT.resolve(), *(root.resolve() for root in STATICFILES_DIRS)]
    if any(
        private_root.is_relative_to(root) or root.is_relative_to(private_root)
        for root in public_roots
    ):
        raise ImproperlyConfigured("Recruitment PDFs must be separate from static directories.")

# Standalone ingestion only; no scheduler is registered by Django startup.
RECRUITMENT_SCOPE = os.getenv("GOVMATCH_RECRUITMENT_SCOPE", "core").strip().lower()
if RECRUITMENT_SCOPE == "core":
    INGESTION_ENABLED_SOURCES = ingestion_sources(
        os.getenv("GOVMATCH_CORE_SOURCES", ",".join(REGISTRY))
    )
    if set(INGESTION_ENABLED_SOURCES) - REGISTRY.keys():
        raise ImproperlyConfigured("Unknown core recruitment feed.")
elif RECRUITMENT_SCOPE == "extended":
    INGESTION_ENABLED_SOURCES = ingestion_sources(
        os.getenv("INGESTION_ENABLED_SOURCES", "SSC,RRB,IBPS,TNPSC")
    )
else:
    raise ImproperlyConfigured("GOVMATCH_RECRUITMENT_SCOPE must be core or extended.")
INGESTION_TIMEOUT = max(1, min(60, float(os.getenv("INGESTION_TIMEOUT", "25"))))
INGESTION_RETRIES = max(0, min(5, int(os.getenv("INGESTION_RETRIES", "2"))))
INGESTION_CRAWL_DELAY = max(0, min(30, float(os.getenv("INGESTION_CRAWL_DELAY", "1"))))
INGESTION_MAX_ITEMS = max(1, min(500, int(os.getenv("INGESTION_MAX_ITEMS", "100"))))
INGESTION_MAX_TEXT = 2_000_000
INGESTION_OCR = boolean("INGESTION_OCR", False)
REVIEW_DIGEST_RECIPIENTS = [s.strip() for s in os.getenv("REVIEW_DIGEST_RECIPIENTS", "").split(",") if s.strip()]
INGESTION_LOG_PATH = BASE_DIR / "logs" / "ingestion.log"

# Session & Cookie Defaults
SESSION_COOKIE_AGE = 28800  # Eight hours
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # Standard Django default so AJAX/templates can work safely
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

LOGIN_URL = "/auth/login"
LOGIN_REDIRECT_URL = "/profiles/"
LOGOUT_REDIRECT_URL = "/?logged_out=1"

# Google OAuth 2.0
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")

# Email Backend Configuration
SMTP_HOST = os.getenv("SMTP_HOST", "")
EMAIL_TIMEOUT = max(1, min(60, int(os.getenv("SMTP_TIMEOUT", "15"))))
DEFAULT_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "noreply@govmatch.gov.in")
if SMTP_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = SMTP_HOST
    EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
    EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
    EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    EMAIL_USE_SSL = boolean("SMTP_USE_SSL", EMAIL_PORT == 465)
    EMAIL_USE_TLS = boolean("SMTP_USE_TLS", not EMAIL_USE_SSL)
    if EMAIL_USE_SSL and EMAIL_USE_TLS:
        raise ImproperlyConfigured("Choose SMTP TLS or SSL, not both.")
    if ENVIRONMENT == "production" and not (EMAIL_USE_TLS or EMAIL_USE_SSL):
        raise ImproperlyConfigured("Production SMTP requires TLS or SSL.")
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    if ENVIRONMENT == "production":
        raise ImproperlyConfigured(
            "Production requires SMTP_HOST for account verification delivery."
        )

if ENVIRONMENT == "production":
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

CSRF_TRUSTED_ORIGINS = origins("CSRF_TRUSTED_ORIGINS", secure=ENVIRONMENT == "production")
SECURE_SSL_REDIRECT = ENVIRONMENT == "production"
SECURE_HSTS_SECONDS = int(
    os.getenv("DJANGO_HSTS_SECONDS", "3600" if ENVIRONMENT == "production" else "0")
)
if SECURE_HSTS_SECONDS < 0:
    raise ImproperlyConfigured("DJANGO_HSTS_SECONDS cannot be negative.")
SECURE_HSTS_INCLUDE_SUBDOMAINS = boolean("DJANGO_HSTS_INCLUDE_SUBDOMAINS")
SECURE_HSTS_PRELOAD = boolean("DJANGO_HSTS_PRELOAD")
SECURE_REFERRER_POLICY = "same-origin"
if boolean("DJANGO_TRUST_PROXY_HEADERS"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if ENVIRONMENT == "production":
    DEFAULT_EXCEPTION_REPORTER_FILTER = "config.logging.PrivateExceptionReporterFilter"
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"private": {"()": "config.logging.PrivateFormatter"}},
        "handlers": {"private_console": {"class": "logging.StreamHandler", "formatter": "private"}},
        "root": {"handlers": ["private_console"], "level": "WARNING"},
        "loggers": {
            name: {"handlers": ["private_console"], "level": "INFO", "propagate": False}
            for name in (
                "django",
                "django.server",
                "uvicorn.access",
                "uvicorn.error",
                "govmatch",
                "recruitment.ingestion",
                "notifications",
                "accounts",
                "eligibility",
            )
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
