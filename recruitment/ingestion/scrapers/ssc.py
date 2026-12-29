"""Staff Selection Commission (SSC) scraper."""

import logging
import re
from html import unescape
from urllib.parse import quote, urlencode, urljoin, urlsplit
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem, today_ist
from recruitment.ingestion.http import IngestionError

logger = logging.getLogger(__name__)
BOARD_SIZE = 15


def board_page_size(meta, page, requested):
    # SSC sometimes overrides the first request. Never change offsets mid-scan.
    reported = str(meta.get("totalPerpage", BOARD_SIZE))
    if page == 1 and reported in {"10", "100"}:
        return int(reported)
    return requested


def board_url(page, size=BOARD_SIZE):
    params = {
        "page": page, "limit": size, "contentType": "notice-boards", "key": "createdAt",
        "order": "DESC", "isAttachment": "true", "language": "english",
        "attributes": "id,headline,examId,contentType,redirectUrl,startDate,endDate,language,createdAt",
    }
    return "https://ssc.gov.in/api/general-website/portal/notice-boards?" + urlencode(params, safe=",")


def board_items(row):
    key = row["id"]
    title = " ".join(unescape(row["headline"]).split())
    if not key or not title or row["contentType"] != "notice-boards" or not row.get("attachments"):
        raise ValueError("Incomplete notice")
    for attachment in row["attachments"]:
        path = attachment["path"].replace("\\", "/")
        if (
            attachment["attIdtyfrId"] != key or attachment["type"] != "application/pdf"
            or not re.fullmatch(r"uploads/masterData/NoticeBoards/[^/%?#:\x00-\x1f]+\.pdf", path, re.I)
        ):
            raise ValueError("Unbound or invalid attachment")
        url = "https://ssc.gov.in/api/attachment/" + quote(path)
        # Board display dates and account login links do not prove application terms.
        yield ScrapedItem(title=title, url=url, source_code="SSC", pdf_url=url)


class SSCScraper(BaseScraper):
    """Scraper for SSC notices and candidate corner."""

    source_name = "Staff Selection Commission"
    source_code = "SSC"
    base_url = "https://ssc.gov.in"
    notices_url = "https://ssc.gov.in/candidate-corner/home"

    def scrape(self) -> list[ScrapedItem]:
        items = []
        seen = set()
        total = None
        self.window = {"rows": 0, "total": None}
        with self.client_context() as client:
            try:
                size = BOARD_SIZE
                for page in range(1, 4):
                    response = client.get(board_url(page, size))
                    if urlsplit(str(response.url)).hostname != "ssc.gov.in":
                        raise ValueError("Unexpected listing host")
                    payload = response.json()
                    meta = payload["paginate"]
                    rows = payload["data"]
                    size = board_page_size(meta, page, size)
                    if (
                        str(payload["statusCode"]) != "200" or meta["currentPage"] != page
                        or total not in (None, meta["totalRecords"])
                        or not isinstance(rows, list) or not rows
                        or str(meta.get("totalPerpage", BOARD_SIZE)) != str(size)
                        or len(rows) != min(size, meta["totalRecords"] - len(seen))
                    ):
                        raise ValueError("Unverified listing window")
                    total = meta["totalRecords"]
                    self.window["total"] = total
                    for row in rows[:30 - len(seen)]:
                        if row["id"] in seen:
                            raise ValueError("Overlapping pages")
                        seen.add(row["id"])
                        self.window["rows"] += 1
                        try:
                            items.extend(board_items(row))
                        except (KeyError, TypeError, AttributeError, ValueError):
                            self.errors.append("ssc_invalid_attachment")
                    if len(seen) == total or len(seen) >= 30:
                        break
            except (IngestionError, KeyError, TypeError, AttributeError, ValueError):
                self.errors.append("ssc_board_incomplete")
            if not items and not client.blocked:
                return self._html_fallback()
        return items

    def _html_fallback(self):
        if not self.check_robots_allowed(self.base_url):
            return []
        items: list[ScrapedItem] = []
        try:
            resp = self.client.get(self.notices_url)
            if resp.status_code == 200:
                parser = HTMLParser(resp.text)
                for link in parser.css("a"):
                    href = link.attributes.get("href", "")
                    text = (link.text() or "").strip()
                    if not href or len(text) < 5:
                        continue
                    is_pdf = href.lower().endswith(".pdf")
                    is_notice = any(
                        (
                            k in text.lower()
                            for k in (
                                "notice",
                                "recruitment",
                                "examination",
                                "cgl",
                                "chsl",
                                "je",
                                "mts",
                                "cpo",
                            )
                        )
                    )
                    if is_pdf or is_notice:
                        full_url = urljoin(self.base_url, href)
                        items.append(
                            ScrapedItem(
                                title=text,
                                url=full_url,
                                source_code=self.source_code,
                                published_on=today_ist(),
                                pdf_url=full_url if is_pdf else None,
                            )
                        )
        except Exception:
            self.errors.append("discovery_error")
            logger.warning("Source discovery event")
        return items
