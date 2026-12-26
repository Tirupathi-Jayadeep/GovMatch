"""Tamil Nadu Public Service Commission (TNPSC) scraper."""

import logging
from urllib.parse import urljoin
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem, today_ist

logger = logging.getLogger(__name__)


class TNPSCScraper(BaseScraper):
    """Scraper for TNPSC notifications."""

    source_name = "Tamil Nadu Public Service Commission"
    source_code = "TNPSC"
    base_url = "https://www.tnpsc.gov.in"
    notices_url = "https://www.tnpsc.gov.in/english/notifications.aspx"

    def scrape(self) -> list[ScrapedItem]:
        if not self.check_robots_allowed(self.base_url):
            return []
        items: list[ScrapedItem] = []
        headers = {
            "User-Agent": "GovMatch-Bot/0.2 (+https://govmatch.gov.in; recruitment-monitoring)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            with self.client_context() as client:
                resp = client.get(self.notices_url, headers=headers)
                if resp.status_code == 200:
                    parser = HTMLParser(resp.text)
                    for link in parser.css("a"):
                        href = link.attributes.get("href", "")
                        text = (link.text() or "").strip()
                        if not href or len(text) < 6:
                            continue
                        is_pdf = href.lower().endswith(".pdf")
                        is_group = any(
                            (
                                k in text.lower()
                                for k in ("group", "notification", "direct recruitment", "combined")
                            )
                        )
                        if is_pdf or is_group:
                            full_url = urljoin(self.base_url, href)
                            apply_link = "https://apply.tnpscexams.in"
                            items.append(
                                ScrapedItem(
                                    title=text,
                                    url=full_url,
                                    source_code=self.source_code,
                                    published_on=today_ist(),
                                    apply_url=apply_link,
                                    pdf_url=full_url if is_pdf else None,
                                )
                            )
        except Exception:
            self.errors.append("discovery_error")
            logger.warning("Source discovery event")
        return items
