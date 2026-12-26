"""District recruitment pages provide leads, not verified employers or deadlines."""

import re
from dataclasses import dataclass
from datetime import date, datetime

from selectolax.lexbor import LexborHTMLParser

from recruitment.ingestion.http import IngestionError, canonical_url
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem

HEADERS = ["title", "description", "start date", "end date", "file"]
EMPTY = {"sorry. no recruitment as of now", "sorry, no notice matched this category."}
MAX_PAGES = 5


@dataclass(kw_only=True)
class DistrictItem(ScrapedItem):
    listing_start: date
    listing_end: date
    supplementary: tuple[str, ...]

    @property
    def review_context(self):
        return (
            f"District display dates {self.listing_start} to {self.listing_end}. "
            "Verify employer, engagement, application window and eligibility against the "
            "official documents. Display dates do not establish application deadlines."
            + "".join(f"\nRelated document: {url}" for url in self.supplementary)
        )


def _text(node):
    return " ".join(node.text(separator=" ").split())


def _listing_date(node):
    value = _text(node)
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", value):
        raise ValueError
    return datetime.strptime(value, "%d/%m/%Y").date()


class DistrictScraper(BaseScraper):
    heading = "recruitment"

    def __init_subclass__(cls, district, folder, code=None, path="notice_category/recruitment"):
        super().__init_subclass__()
        cls.source_code = "AP_" + (code or district.upper())
        display = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", district)
        cls.source_name = f"{display} district recruitment"
        cls.base_url = f"https://{district.lower()}.ap.gov.in"
        cls.notices_url = f"{cls.base_url}/{path}/"
        cls.folder = folder

    def _row(self, cells):
        if len(cells) != 5:
            raise ValueError
        title = _text(cells[0])
        start, end = map(_listing_date, cells[2:4])
        if not title or len(title) > 500 or end < start:
            raise ValueError
        combined = title + " " + _text(cells[1])
        if re.search(r"\b(merit lists?|selection lists?|selected candidates|admissions?|results?)\b",
                     title, re.I):
            return None
        if not re.search(r"recruit|vacan|filling up|notification|walk.in|corrigend|cancel|"
                         r"amendment|withdraw|extension|addendum", combined, re.I):
            raise ValueError

        primary, related = [], []
        for link in cells[4].css("a"):
            href = link.attributes.get("href") or ""
            match = re.fullmatch(
                r"https://cdn\.s3waas\.gov\.in/(s3[0-9a-f]{32})/uploads/\d{4}/"
                r"(?:0[1-9]|1[0-2])/[A-Za-z0-9_-]+\.pdf", href,
            )
            if not match or match[1] != self.folder:
                raise ValueError
            target = primary if re.match(r"^View\b", _text(link), re.I) else related
            target.append(canonical_url(href))
        if len(primary) != 1 or len(set(primary + related)) != 1 + len(related):
            raise ValueError
        return DistrictItem(
            source_code=self.source_code, title=title, url=primary[0], pdf_url=primary[0],
            listing_start=start, listing_end=end, supplementary=tuple(related),
        )

    def _page(self, response, url):
        doc = LexborHTMLParser(response.content)
        headings = doc.css("h1")
        if str(response.url) != url or not any(_text(h).lower() == self.heading for h in headings):
            raise ValueError
        tables = [table for table in doc.css("table")
                  if [_text(x).lower() for x in table.css("th")] == HEADERS]
        empty = any(_text(p).lower() in EMPTY for p in doc.css("p"))
        if empty and not doc.css("table td"):
            return []
        if empty or len(tables) != 1:
            raise ValueError
        rows = [tr.css("td") for tr in tables[0].css("tr") if not tr.css("th")]
        if not rows:
            raise ValueError
        return rows

    def scrape(self):
        self.window = {"rows": 0, "excluded": 0, "pages": 0, "verified_empty": False}
        items = {}
        conflicts = set()
        url = self.notices_url
        with self.client_context() as client:
            for page in range(1, MAX_PAGES + 1):
                try:
                    response = client.get(url)
                    rows = self._page(response, url)
                except IngestionError as exc:
                    if exc.code not in self.errors:
                        self.errors.append(exc.code)
                    break
                except ValueError:
                    self.errors.append("district_listing_changed")
                    break
                self.window["pages"] += 1
                if not rows:
                    self.window["verified_empty"] = page == 1
                    break
                self.window["rows"] += len(rows)
                for cells in rows:
                    try:
                        item = self._row(cells)
                    except (ValueError, IngestionError):
                        self.errors.append("district_unverified_row")
                        continue
                    if not item:
                        self.window["excluded"] += 1
                    elif item.url in items:
                        conflicts.add(item.url)
                        self.errors.append("district_duplicate_attachment")
                    else:
                        items[item.url] = item
                url = f"{self.notices_url}page/{page + 1}/"
                if not any(link.attributes.get("href") == url
                           for link in LexborHTMLParser(response.content).css("a[href]")):
                    break
            else:
                self.errors.append("district_page_limit")
        return [item for key, item in items.items() if key not in conflicts]


class Chittoor(DistrictScraper, district="Chittoor", folder="s333e75ff09dd601bbe69f351039152189"):
    pass


class Kakinada(DistrictScraper, district="Kakinada", folder="s3c74d97b01eae257e44aa9d5bade97baf"):
    pass


class Annamayya(DistrictScraper, district="Annamayya", folder="s31be3bc32e6564055d5ca3e5a354acbef"):
    pass


class Tirupati(DistrictScraper, district="Tirupati", folder="s3ca8155f4d27f205953f9d3d7974bdd70"):
    pass


class Kurnool(DistrictScraper, district="Kurnool", folder="s37f24d240521d99071c93af3917215ef7"):
    pass


class Palnadu(DistrictScraper, district="Palnadu", folder="s3e4da3b7fbbce2345d7772b0674a318d5"):
    pass


class Krishna(DistrictScraper, district="Krishna", folder="s3c399862d3b9d6b76c8436e924a68c45b"):
    pass


class NTR(DistrictScraper, district="NTR",
          folder="s39461cce28ebe3e76fb4b931c35a169b0"):
    def _row(self, cells):
        if (len(cells) == 5 and "3301035-FINO1-HROPDPP(RRD)" in _text(cells[1])
                and "freeze on recruitment" in _text(cells[1]).lower()
                and [link.attributes.get("href") for link in cells[4].css("a")] == [
                    f"https://cdn.s3waas.gov.in/{self.folder}/uploads/2026/07/17847030406786.pdf"
                ]):
            return None
        return super()._row(cells)


class Prakasam(DistrictScraper, district="Prakasam",
               folder="s3f3f27a324736617f20abbf2ffd806f6d"):
    pass


class Visakhapatnam(DistrictScraper, district="Visakhapatnam", path="recruitment",
                    folder="s32d6cc4b2d139a53512fb8cbb3086ae2e"):
    pass


class Bapatla(DistrictScraper, district="Bapatla", path="notice_category/recruitments",
              folder="s345c48cce2e2d7fbdea1afc51c7c6ad26"):
    heading = "recruitments"


class Ananthapuramu(DistrictScraper, district="Ananthapuramu",
                    folder="s333e8075e9970de0cfea955afd4644bb2"):
    pass


class Eluru(DistrictScraper, district="Eluru",
            folder="s3eccbc87e4b5ce2fe28308fd9f2a7baf3"):
    pass


class WestGodavari(DistrictScraper, district="WestGodavari", path="notice_category/recruitment-en",
                   folder="s381448138f5f163ccdba4acc69819f280"):
    pass


class AlluriSitharamaRaju(DistrictScraper, district="AlluriSitharamaRaju", code="ASR",
                          folder="s3ccb1d45fb76f7c5a0bf619f979c6cf36"):
    pass


class Konaseema(DistrictScraper, district="Konaseema",
                folder="s3c51ce410c124a10e0db5e4b97fc2af39"):
    pass


class EastGodavari(DistrictScraper, district="EastGodavari",
                   folder="s36f3ef77ac0e3619e98159e9b6febf557"):
    pass


class Markapuram(DistrictScraper, district="Markapuram",
                 folder="s38f7d807e1f53eff5f9efbe5cb81090fb"):
    pass


class Nandyal(DistrictScraper, district="Nandyal",
              folder="s319b650660b253761af189682e03501dd"):
    pass


class ParvathipuramManyam(DistrictScraper, district="ParvathipuramManyam", code="MANYAM",
                          folder="s31679091c5a880faf6fb5e6087eb1b2dc"):
    pass


class Polavaram(DistrictScraper, district="Polavaram",
                folder="s361b4a64be663682e8cb037d9719ad8cd"):
    pass


class SriSathyaSai(DistrictScraper, district="SriSathyaSai",
                   folder="s3647bba344396e7c8170902bcf2e15551"):
    pass


class Vizianagaram(DistrictScraper, district="Vizianagaram",
                   folder="s3cee631121c2ec9232f3a2f028ad5c89b"):
    pass


class Kadapa(DistrictScraper, district="Kadapa",
             folder="s37dcd340d84f762eba80aa538b0c527f7"):
    pass


DISTRICT_SCRAPERS = (
    Chittoor, Kakinada, Annamayya, Tirupati, Kurnool, Palnadu, Krishna,
    NTR, Prakasam, Visakhapatnam, Bapatla, Ananthapuramu, Eluru, WestGodavari,
    AlluriSitharamaRaju, Konaseema, EastGodavari, Markapuram, Nandyal,
    ParvathipuramManyam, Polavaram, SriSathyaSai, Vizianagaram, Kadapa,
)
