"""APCRDA careers table. Listing dates describe the application period, not publication."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
import re
from urllib.parse import urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser

from recruitment.ingestion.http import IngestionError, canonical_url
from recruitment.ingestion.pdf import extract_text
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem

HEADERS = (
    "S.No",
    "Notification Type",
    "Notification",
    "Start Date",
    "End Date",
    "Document",
    "Application Link",
)
PDF_PATH = r"/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/[A-Za-z0-9_-]+\.pdf"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _text(node):
    return " ".join(node.text(separator=" ").split())


def _instant(value):
    # Do not depend on the server's locale for English month names or AM/PM.
    match = re.fullmatch(r"(\d{2})-([A-Za-z]{3})-(\d{4}) (0?[1-9]|1[012]):(\d{2}) (AM|PM)", value)
    if not match:
        raise ValueError
    day, month, year, hour, minute, period = match.groups()
    return datetime(
        int(year),
        MONTHS.index(month.title()) + 1,
        int(day),
        int(hour) % 12 + 12 * (period == "PM"),
        int(minute),
    )


@dataclass(kw_only=True)
class ContractItem(ScrapedItem):
    application_start: date


class APCRDAScraper(BaseScraper):
    source_name = "AP Capital Region Development Authority"
    source_code = "APCRDA"
    base_url = "https://crda.ap.gov.in"
    notices_url = base_url + "/APCRDAV2/Views/Careers_View.aspx"

    def _link(self, cell, pattern):
        links = cell.css("a")
        if len(links) != 1:
            raise ValueError
        href = links[0].attributes.get("href") or ""
        if not href or any(c in href for c in "#?\\") or ".." in href:
            raise ValueError
        url = canonical_url(urljoin(self.notices_url, href))
        if not url.startswith(self.base_url + "/") or not re.fullmatch(pattern, urlsplit(url).path):
            raise ValueError
        return url

    def _row(self, cells):
        if len(cells) != 7 or not _text(cells[0]).isdigit():
            raise ValueError
        kind = _text(cells[1]).lower()
        if kind in {"internship", "apprenticeship", "outsourcing"}:
            return None
        match = re.fullmatch(r"Notification No\s*-\s*(\d{1,4}/\d{4})", _text(cells[2]), re.I)
        if kind != "contract" or not match:
            raise ValueError
        start, end = map(_instant, map(_text, cells[3:5]))
        if end <= start:
            raise ValueError
        pdf = self._link(cells[5], PDF_PATH)
        apply = self._link(cells[6], "/Careers/General/login") if cells[6].css("a") else None
        return ContractItem(
            title=f"APCRDA Contract Notification {match[1]}",
            url=pdf,
            pdf_url=pdf,
            apply_url=apply,
            source_code=self.source_code,
            last_date=end.date(),
            closing_time=end.time(),
            application_start=start.date(),
        )

    def scrape(self):
        self.window = {"rows": 0, "excluded": 0}
        try:
            with self.client_context() as client:
                response = client.get(self.notices_url)
        except IngestionError as exc:
            if exc.code not in self.errors:
                self.errors.append(exc.code)
            return []
        tables = LexborHTMLParser(response.content).css("table#GrdJobOpeningList")
        if (
            str(response.url) != self.notices_url
            or len(tables) != 1
            or tuple(map(_text, tables[0].css("th"))) != HEADERS
        ):
            self.errors.append("apcrda_listing_changed")
            return []
        items = []
        for row in tables[0].css("tr"):
            if row.css("th"):
                continue
            self.window["rows"] += 1
            try:
                item = self._row(row.css("td"))
            except (ValueError, IngestionError):
                self.errors.append("apcrda_unverified_row")
                continue
            if item is None:
                self.window["excluded"] += 1
            else:
                items.append(item)
        names = Counter(item.title for item in items)
        urls = Counter(item.url for item in items)
        unique = [item for item in items if names[item.title] == urls[item.url] == 1]
        if len(unique) != len(items):
            self.errors.append("apcrda_conflicting_rows")
        return unique

    @staticmethod
    def validate_document(item, content):
        if not content or not isinstance(item, ContractItem) or not item.last_date:
            raise IngestionError("apcrda_document_mismatch")
        text = " ".join(extract_text(content).split())
        ids = set(re.findall(r"EMPLOYMENT NOTIFICATION No\.\s*(\d+/\d{4})\b", text, re.I))
        windows = set(
            re.findall(
                r"dt\.\s*(\d{2}\.\d{2}\.\d{4})\s+to\s+dt\.\s*(\d{2}\.\d{2}\.\d{4})\b",
                text,
                re.I,
            )
        )
        expected = (
            item.application_start.strftime("%d.%m.%Y"),
            item.last_date.strftime("%d.%m.%Y"),
        )
        if ids != {item.title.split()[-1]} or windows != {expected}:
            raise IngestionError("apcrda_document_mismatch")
