"""Only reviewed materials for the current edition of an applied post."""

from recruitment.models import PreparationResource
from recruitment.validators import safe_official_url


def current_resources(post):
    notice = post.notification
    if (notice.review_state != "approved" or not notice.is_current or notice.awaiting_publication()
            or notice.status not in ("new", "reviewed", "corrigendum")):
        return []
    version = notice.review_fingerprint()
    return [
        item for item in post.resources.all()
        if item.verified_at and item.notice_version == version
        and item.kind in PreparationResource.Kind.values
        and item.resource_version == item.fingerprint()
        and safe_official_url(item.url).startswith("https://")
    ]
