import logging
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from accounts.models import AuthThrottleBucket

logger = logging.getLogger("accounts.security")


class DatabaseRateLimiter:
    def _key(self, value):
        return salted_hmac("govmatch.auth-throttle", value, algorithm="sha256").hexdigest()

    def consume(self, key, max_attempts, window_seconds):
        """Reserve an attempt atomically across processes; database failure denies access."""
        now = timezone.now()
        try:
            with transaction.atomic():
                digest = self._key(key)
                AuthThrottleBucket.objects.get_or_create(
                    key=digest,
                    defaults={
                        "started_at": now,
                        "window_seconds": window_seconds,
                        "expires_at": now + timedelta(seconds=window_seconds),
                    },
                )
                bucket = AuthThrottleBucket.objects.select_for_update().get(pk=digest)
                if bucket.expires_at <= now:
                    bucket.started_at, bucket.attempts = now, 0
                    bucket.window_seconds = window_seconds
                    bucket.expires_at = now + timedelta(seconds=window_seconds)
                if bucket.attempts >= max_attempts:
                    return False, max(1, int((bucket.expires_at - now).total_seconds()) + 1)
                bucket.attempts += 1
                bucket.save(
                    update_fields=["started_at", "attempts", "window_seconds", "expires_at"]
                )
                return True, 0
        except DatabaseError:
            logger.error("Authentication throttle unavailable")
            return False, 60

    def reset(self, key):
        AuthThrottleBucket.objects.filter(pk=self._key(key)).delete()

    def clear(self):
        """Test fixture reset; never exposed through an HTTP endpoint."""
        AuthThrottleBucket.objects.all().delete()
