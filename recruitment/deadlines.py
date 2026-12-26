"""Application deadlines use Indian local time. Date-only notices retain the whole day."""

from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone


def ist_now():
    return timezone.localtime(timezone=ZoneInfo("Asia/Kolkata"))


def expired_filter(today, prefix="", *, clock=None):
    clock = clock or ist_now().time()
    return Q(**{prefix + "last_date__lt": today}) | Q(**{
        prefix + "last_date": today, prefix + "closing_time__lte": clock,
    })
