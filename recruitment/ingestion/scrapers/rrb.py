"""Railway Recruitment Board (RRB) scraper."""

import logging
from urllib.parse import urljoin
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem, today_ist

logger = logging.getLogger(__name__)


class RRBScraper(BaseScraper):
    """Scraper for Railway Recruitment Control Board (RRCB) & RRB CEN notices."""

    source_name = "RRB"
    source_code = "RRB"
    base_url = "https://www.rrcb.gov.in"
    notices_url = "https://www.rrcb.gov.in/rrbs.html"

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
                resp = client.get(self.base_url, headers=headers)
                if resp.status_code == 200:
                    parser = HTMLParser(resp.text)
                    for link in parser.css("a"):
                        href = link.attributes.get("href", "")
                        text = (link.text() or "").strip()
                        if not href or len(text) < 5:
                            continue
                        is_pdf = href.lower().endswith(".pdf")
                        is_cen = any(
                            (
                                k in text.lower()
                                for k in (
                                    "cen",
                                    "recruitment",
                                    "notice",
                                    "ntpc",
                                    "je",
                                    "alp",
                                    "technician",
                                )
                            )
                        )
                        if is_pdf or is_cen:
                            full_url = urljoin(self.base_url, href)
                            apply_link = "https://www.rrbapply.gov.in"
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
