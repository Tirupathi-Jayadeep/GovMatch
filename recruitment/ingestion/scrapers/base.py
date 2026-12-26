"""Discovery contracts shared by source-specific scrapers."""

from abc import ABC, abstractmethod
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date, time
from zoneinfo import ZoneInfo

from django.utils import timezone

from recruitment.ingestion.http import SafeHTTPClient


def today_ist():
    return timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))


@dataclass
class ScrapedItem:
    title: str
    url: str
    source_code: str
    published_on: date | None = None
    last_date: date | None = None
    apply_url: str | None = None
    pdf_url: str | None = None
    publication_inferred: bool = True
    closing_time: time | None = None


class BaseScraper(ABC):
    def __init__(self, client=None):
        self.client = client or SafeHTTPClient()
        self.errors = self.client.errors
        self.owns_client = client is None

    def client_context(self):
        return self.client if self.owns_client else nullcontext(self.client)

    def check_robots_allowed(self, target_url):
        return self.client.robots_allowed(target_url)

    @abstractmethod
    def scrape(self):
        raise NotImplementedError
