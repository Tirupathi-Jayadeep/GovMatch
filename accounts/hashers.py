"""Bounded compatibility for the frozen GovMatch PBKDF2 serialization."""

import hashlib
import re
import secrets

from django.contrib.auth.hashers import BasePasswordHasher

LEGACY_PATTERN = re.compile(r"pbkdf2:sha256:600000\$([0-9a-f]{32})\$([0-9a-f]{64})\Z")


def legacy_parts(value):
    if not isinstance(value, str) or len(value) != 118:
        raise ValueError("unsupported_legacy_password_format")
    match = LEGACY_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("unsupported_legacy_password_format")
    return bytes.fromhex(match[1]), bytes.fromhex(match[2])


def prepare_legacy_password(value):
    """Add an algorithm tag without changing the salt, digest or password itself."""
    legacy_parts(value)
    return "gmlegacy$" + value  # 127 characters, within Django's 128-character field.


class GovMatchLegacyPasswordHasher(BasePasswordHasher):
    algorithm = "gmlegacy"

    def salt(self):
        return secrets.token_hex(16)

    def encode(self, password, salt, iterations=600_000):
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            raise ValueError("unsupported_legacy_password_length")
        if iterations != 600_000 or re.fullmatch(r"[0-9a-f]{32}", salt) is None:
            raise ValueError("unsupported_legacy_password_parameters")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
        )
        return prepare_legacy_password(f"pbkdf2:sha256:{iterations}${salt}${digest.hex()}")

    def verify(self, password, encoded):
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            return False
        try:
            if not encoded.startswith(self.algorithm + "$"):
                return False
            salt, expected = legacy_parts(encoded[len(self.algorithm) + 1 :])
        except (ValueError, TypeError, AttributeError):
            return False
        computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
        return secrets.compare_digest(expected, computed)

    def must_update(self, encoded):
        return True  # Successful login upgrades to Django's first/default hasher.

    def harden_runtime(self, password, encoded):
        return None

    def safe_summary(self, encoded):
        return {
            "algorithm": self.algorithm,
            "iterations": 600_000,
            "salt": "********",
            "hash": "********",
        }
