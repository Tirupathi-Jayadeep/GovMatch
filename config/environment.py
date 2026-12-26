"""Explicit environment parsing for production security settings."""

import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


# Explicit opt-in roster. Registering a new adapter must not enable it automatically.
AP_DISTRICTS = (
    "AP_CHITTOOR", "AP_KAKINADA", "AP_ANNAMAYYA", "AP_TIRUPATI", "AP_KURNOOL",
    "AP_PALNADU", "AP_KRISHNA", "AP_NTR", "AP_PRAKASAM", "AP_VISAKHAPATNAM",
    "AP_BAPATLA", "AP_ANANTHAPURAMU", "AP_ELURU", "AP_WESTGODAVARI", "AP_ASR",
    "AP_KONASEEMA", "AP_EASTGODAVARI", "AP_MARKAPURAM", "AP_NANDYAL", "AP_MANYAM",
    "AP_POLAVARAM", "AP_SRISATHYASAI", "AP_VIZIANAGARAM", "AP_KADAPA",
)


def ingestion_sources(value):
    codes = [part.strip().upper() for part in value.split(",")]
    return list(dict.fromkeys(
        code for item in codes if item
        for code in (AP_DISTRICTS if item == "AP_DISTRICTS" else (item,))
    ))


def boolean(name, default=False):
    value = os.getenv(name, str(default)).strip().lower()
    if value not in {"true", "false", "1", "0"}:
        raise ImproperlyConfigured(f"{name} must be true or false.")
    return value in {"true", "1"}


def origins(name, *, secure):
    values = [v.strip() for v in os.getenv(name, "").split(",") if v.strip()]
    for value in values:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in ({"https"} if secure else {"http", "https"})
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
            or "*" in value
            or any(ord(char) < 33 for char in value)
        ):
            raise ImproperlyConfigured(f"{name} must contain explicit valid web origins.")
    return values
