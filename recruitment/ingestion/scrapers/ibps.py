"""Institute of Banking Personnel Selection (IBPS) scraper.

IBPS.in uses a multi-level navigation:
  Homepage → Category pages (e.g. /regional-rural-bank/, /clerical-cadre/)
           → CRP cycle pages (e.g. /rural-bank-xv/, /clerical-cadre-xv/)
                → Actual PDF notifications embedded as download links

This scraper performs a 2-level crawl to reach the actual PDF notifications.
"""

import logging
import re
from datetime import date
from typing import Optional
from urllib.parse import urljoin, urlparse
from recruitment.ingestion.http import SafeHTTPClient
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem, today_ist

logger = logging.getLogger(__name__)
_IBPS_CATEGORY_SLUGS = (
    "regional-rural-bank",
    "clerical-cadre",
    "management-trainees",
    "specialist-officers",
    "recruitment",
    "public-sector-bank",
)
_CRP_CYCLE_KEYWORDS = (
    "rural-bank-",
    "clerical-cadre-",
    "management-trainees-",
    "specialist-officer",
    "crp-",
    "rrb-",
    "clerk-",
    "po-mt-",
)
_MONTH_MAP = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_DATE_PATTERN = re.compile(
    "(\\d{1,2})\\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|January|February|March|April|May|June|July|August|September|October|November|December)\\s+(\\d{4})",
    re.IGNORECASE,
)


def _parse_ibps_date(text: str) -> Optional[date]:
    """Parse a date string like '25 Sep 2026' into a date object."""
    m = _DATE_PATTERN.search(text)
    if m:
        try:
            day = int(m.group(1))
            month = _MONTH_MAP.get(m.group(2).lower())
            year = int(m.group(3))
            if month and 1 <= day <= 31 and (2020 <= year <= 2030):
                return date(year, month, day)
        except (ValueError, KeyError):
            pass
    return None


def _is_ibps_internal_link(href: str) -> bool:
    """Check if a URL points to an IBPS internal page (not external)."""
    parsed = urlparse(href)
    host = parsed.hostname or ""
    return host in ("", "www.ibps.in", "ibps.in")


def _is_category_page(href: str) -> bool:
    """Check if a URL points to a known IBPS category listing page."""
    path = urlparse(href).path.lower().rstrip("/")
    return any((slug in path for slug in _IBPS_CATEGORY_SLUGS))


def _is_cycle_page(href: str) -> bool:
    """Check if a URL points to a specific CRP cycle page (e.g. /rural-bank-xv/)."""
    path = urlparse(href).path.lower()
    return any((kw in path for kw in _CRP_CYCLE_KEYWORDS)) and (not path.endswith(".pdf"))


class IBPSScraper(BaseScraper):
    """Scraper for IBPS recruitment notices with multi-level crawling."""

    source_name = "Institute of Banking Personnel Selection"
    source_code = "IBPS"
    base_url = "https://www.ibps.in"
    notices_url = "https://www.ibps.in"
    _category_urls = [
        "https://www.ibps.in/index.php/regional-rural-bank/",
        "https://www.ibps.in/index.php/clerical-cadre/",
        "https://www.ibps.in/index.php/management-trainees/",
        "https://www.ibps.in/index.php/specialist-officers/",
        "https://www.ibps.in/index.php/recruitment/",
    ]

    def scrape(self) -> list[ScrapedItem]:
        if not self.check_robots_allowed(self.base_url):
            logger.info("Source discovery event")
            return []
        items: list[ScrapedItem] = []
        seen_urls: set[str] = set()
        headers = {
            "User-Agent": "GovMatch-Bot/0.2 (+https://govmatch.gov.in; recruitment-monitoring)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            with self.client_context() as client:
                cycle_urls: list[str] = []
                for cat_url in self._category_urls:
                    sub_links = self._get_cycle_links(client, cat_url, headers)
                    cycle_urls.extend(sub_links)
                cycle_urls.append(self.base_url)
                cycle_urls = list(dict.fromkeys(cycle_urls))
                logger.info("Source discovery event")
                for cycle_url in cycle_urls[:15]:
                    page_items = self._scrape_cycle_page(client, cycle_url, headers, seen_urls)
                    items.extend(page_items)
        except Exception:
            self.errors.append("discovery_error")
            logger.warning("Source discovery event")
        logger.info("Source discovery event")
        return items

    def _get_cycle_links(
        self, client: SafeHTTPClient, category_url: str, headers: dict
    ) -> list[str]:
        """Fetch a category listing page and extract links to CRP cycle sub-pages."""
        links: list[str] = []
        try:
            resp = client.get(category_url, headers=headers)
            if resp.status_code != 200:
                logger.warning("Source discovery event")
                return links
            parser = HTMLParser(resp.text)
            for a_tag in parser.css("a"):
                href = a_tag.attributes.get("href", "").strip()
                if not href:
                    continue
                full_url = urljoin(self.base_url, href)
                if _is_ibps_internal_link(full_url) and _is_cycle_page(full_url):
                    links.append(full_url)
        except Exception:
            self.errors.append("discovery_error")
            logger.warning("Source discovery event")
        return list(dict.fromkeys(links))

    def _scrape_cycle_page(
        self, client: SafeHTTPClient, cycle_url: str, headers: dict, seen_urls: set[str]
    ) -> list[ScrapedItem]:
        """Scrape a specific CRP cycle page for PDF notification links.

        IBPS cycle pages embed PDFs in <a> tags wrapping .detail-section divs.
        Structure:
            <a href="https://www.ibps.in/wp-content/uploads/XXX.pdf">
              <div class="detail-section">
                <div class="detail-list">
                  <div class="detail-first-heading">25 Sep 2026</div>
                  <div class="detail-second-heading">Description text</div>
                </div>
              </div>
            </a>
        """
        items: list[ScrapedItem] = []
        try:
            resp = client.get(cycle_url, headers=headers)
            if resp.status_code != 200:
                logger.warning("Source discovery event")
                return items
            parser = HTMLParser(resp.text)
            for a_tag in parser.css("a"):
                href = a_tag.attributes.get("href", "").strip()
                if not href:
                    continue
                full_url = urljoin(self.base_url, href)
                is_pdf = full_url.lower().endswith(".pdf")
                if not is_pdf:
                    continue
                if full_url in seen_urls:
                    continue
                title = ""
                pub_date = None
                detail_heading = a_tag.css_first(".detail-second-heading")
                if detail_heading:
                    title = (detail_heading.text() or "").strip()
                date_heading = a_tag.css_first(".detail-first-heading")
                if date_heading:
                    date_text = (date_heading.text() or "").strip()
                    pub_date = _parse_ibps_date(date_text)
                if not title:
                    title = (a_tag.text() or "").strip()
                title = re.sub("\\s+", " ", title).strip()
                if not title or len(title) < 5:
                    pdf_filename = urlparse(full_url).path.split("/")[-1]
                    title = (
                        pdf_filename.replace(".pdf", "").replace("-", " ").replace("_", " ").title()
                    )
                seen_urls.add(full_url)
                items.append(
                    ScrapedItem(
                        title=title,
                        url=full_url,
                        source_code=self.source_code,
                        published_on=pub_date or today_ist(),
                        publication_inferred=pub_date is None,
                        apply_url="https://ibpsonline.ibps.in",
                        pdf_url=full_url,
                    )
                )
            for a_tag in parser.css("a"):
                href = a_tag.attributes.get("href", "").strip()
                if not href:
                    continue
                full_url = urljoin(self.base_url, href)
                is_pdf = full_url.lower().endswith(".pdf")
                if is_pdf and full_url not in seen_urls:
                    text = (a_tag.text() or "").strip()
                    if not text or len(text) < 5:
                        pdf_filename = urlparse(full_url).path.split("/")[-1]
                        text = (
                            pdf_filename.replace(".pdf", "")
                            .replace("-", " ")
                            .replace("_", " ")
                            .title()
                        )
                    text = re.sub("\\s+", " ", text).strip()
                    seen_urls.add(full_url)
                    items.append(
                        ScrapedItem(
                            title=text,
                            url=full_url,
                            source_code=self.source_code,
                            published_on=today_ist(),
                            apply_url="https://ibpsonline.ibps.in",
                            pdf_url=full_url,
                        )
                    )
            for a_tag in parser.css("a"):
                href = a_tag.attributes.get("href", "").strip()
                text = (a_tag.text() or "").strip()
                if not href or len(text) < 6:
                    continue
                full_url = urljoin(self.base_url, href)
                if full_url in seen_urls or full_url.lower().endswith(".pdf"):
                    continue
                is_notification = any(
                    (
                        k in text.lower()
                        for k in (
                            "notification",
                            "advertisement",
                            "online application",
                            "call letter",
                            "admit card",
                            "result",
                            "score card",
                        )
                    )
                )
                if is_notification and _is_ibps_internal_link(full_url):
                    text = re.sub("\\s+", " ", text).strip()
                    seen_urls.add(full_url)
                    items.append(
                        ScrapedItem(
                            title=text,
                            url=full_url,
                            source_code=self.source_code,
                            published_on=today_ist(),
                            apply_url="https://ibpsonline.ibps.in",
                            pdf_url=None,
                        )
                    )
        except Exception:
            self.errors.append("discovery_error")
            logger.warning("Source discovery event")
        return items
