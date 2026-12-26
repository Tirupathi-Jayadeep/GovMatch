"""Scope new recommendations only. Saved applications retain their original evidence."""
from django.conf import settings
from django.db.models import Q

from recruitment.core import REGISTRY

CATEGORIES = tuple(dict.fromkeys(feed.category for feed in REGISTRY.values()))


def recommendation_filter(category="", prefix="notification__"):
    if settings.RECRUITMENT_SCOPE != "core":
        return Q()
    selected = Q(**{prefix + "pk__in": []})
    for code, authority in REGISTRY.items():
        if category and category != authority.category:
            continue
        codes = [code]
        if code == "UPSC_FEED":
            codes.append("UPSC")
        elif code == "SSC_BOARD":
            codes.append("SSC")
        elif code == "IBPS_CRP":
            codes.append("IBPS")
        elif code == "RRB_CEN":
            codes.append("RRB")
        sources = Q(**{prefix + "source__code__in": codes})
        # Older manually reviewed notices predate Source.code. Still require an
        # exact official document host, and never overrule a conflicting source.
        sources |= Q(**{prefix + "source__code__isnull": True,
                        prefix + "source__name__in": codes})
        sources |= Q(**{prefix + "source__isnull": True, prefix + "ingested_by": "manual"})
        for host in authority.documents:
            selected |= sources & Q(**{prefix + "url__startswith": f"https://{host}/"})
    return selected
