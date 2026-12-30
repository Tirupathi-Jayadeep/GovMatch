"""Bounded public listings. Each item is a document for review, never an inferred job."""
import hashlib
import json
import re
from datetime import datetime
from urllib.parse import quote, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser

from recruitment.core import REGISTRY
from recruitment.ingestion.classifier import classify_document_type
from recruitment.ingestion.http import IngestionError, canonical_url
from recruitment.ingestion.scrapers.base import BaseScraper, ScrapedItem
from recruitment.ingestion.scrapers.ssc import SSCScraper


def text(node):
    return " ".join(node.text(separator=" ").split())


def document_path(code, path):
    # SBI uses versioned document-library links with a UUID after the filename.
    return path.lower().endswith(".pdf") or (code == "SBI" and bool(re.fullmatch(
        r"/documents/\d+/\d+/[^/]+\.pdf/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
        path, re.I)))


def embedded(page, key):
    # Read literal public document metadata without executing page scripts.
    raw = page.html.replace('\\"', '"')
    for match in re.finditer('"' + key + r'"\s*:\s*', raw):
        try:
            value, _ = json.JSONDecoder().raw_decode(raw, match.end())
        except ValueError:
            continue
        yield value


class Feed(BaseScraper):
    def __init_subclass__(cls, code):
        super().__init_subclass__()
        cls.source_code = code
        cls.authority = a = REGISTRY[code]
        cls.source_name = a.label
        cls.notices_url = a.listing
        cls.base_url = urljoin(a.listing, "/")

    def page(self, url):
        result = self.client.get(url)
        if str(result.url) != url or result.status_code != 200:
            raise IngestionError("listing_origin_changed")
        key = url if "?" not in url else "listing-" + hashlib.sha256(url.encode()).hexdigest()
        self.window["pages"][key] = hashlib.sha256(result.content).hexdigest()
        return LexborHTMLParser(result.content)

    def emit(self, title, href, *, published=None, apply=None, listing=None):
        url = canonical_url(quote(urljoin(self.base_url, href), safe=":/?&=+%(),-_~"))
        if (urlsplit(url).hostname not in self.authority.documents
                or not document_path(self.source_code, urlsplit(url).path) or not title.strip()):
            raise IngestionError("unverified_document")
        if apply:
            apply = canonical_url(apply)
        if url not in self.items:
            self.items[url] = ScrapedItem(
                title=title.strip(), url=url, source_code=self.source_code, pdf_url=url,
                published_on=published, publication_inferred=published is None, apply_url=apply,
            )
        self.window["links"].setdefault(url.split("?")[0], []).append(
            (listing or self.notices_url).split("?")[0])

    def scrape(self):
        self.window = {"pages": {}, "links": {}}
        self.items = {}
        with self.client_context():
            for url in (self.notices_url, *self.authority.updates):
                try:
                    self.collect(url, self.page(url))
                except IngestionError as exc:
                    if exc.code not in self.errors:
                        self.errors.append(exc.code)
                    if exc.code in {"robots_denied", "access_denied", "access_control_detected",
                                    "retry_later", "retry_exhausted"}:
                        break
                except (ValueError, KeyError, TypeError, AttributeError):
                    self.errors.append("listing_layout_changed")
        self.window["rows"] = len(self.items)
        return list(self.items.values())


class UPSC(Feed, code="UPSC_FEED"):
    def calendar(self, url, page):
        # Cross-check rendered rows against independently displayed active-exam
        # dates and the attachment name. Never invent a PDF URL from a filename.
        rows = [row for row in page.css("tr") if row.css("td")]
        if not rows:
            raise IngestionError("upsc_calendar_missing")
        for row in rows:
            cells = row.css("td")
            button = row.css_first("button.view-doc-btn[title]")
            if len(cells) != 7 or not button:
                self.errors.append("upsc_calendar_layout")
                continue
            label = text(cells[0])
            filename = button.attributes["title"]
            found = [item for item in self.items.values()
                     if item.title.partition(" · ")[0] == label
                     and item.url.rsplit("/", 1)[-1] == filename]
            calendar = self.window["exams"].get(label)
            if len(found) != 1 or not calendar:
                self.errors.append("upsc_calendar_unbound")
                continue
            published = datetime.strptime(text(cells[1]), "%d/%m/%Y").date()
            cutoff = datetime.strptime(text(cells[4]), "%d/%m/%Y, %I:%M %p")
            calendar.update(notification_date=published.isoformat(),
                            calendar_deadline=text(cells[4]), attachment=filename)
            if (cutoff.date() < published or datetime.strptime(
                    calendar["submission"], "%d %b %Y, %I:%M %p") != cutoff):
                self.errors.append("upsc_deadline_conflict")
                continue
            calendar["confirmed_listing_deadline_ist"] = cutoff.isoformat()
            item, = found
            item.published_on, item.publication_inferred = published, False
            item.last_date, item.closing_time = cutoff.date(), cutoff.time()
            from recruitment.ingestion.upsc_gazette import match_listing

            if rules := match_listing(label, filename, published):
                self.emit(label + " · Gazette rules", rules, published=published, listing=url)
                self.items[rules].last_date = cutoff.date()
                self.items[rules].closing_time = cutoff.time()
                calendar["gazette_rules"] = rules
                # Independent public publisher. Read before the primary PDF host,
                # which may reject access and stop further document requests.
                self.items = {rules: self.items[rules], **self.items}

    def collect(self, url, page):
        if url.endswith("/exam-notification/"):
            self.calendar(url, page)
            return
        if url in self.authority.updates:
            ads = next(embedded(page, "advertisements"), [])
            if not ads:
                raise IngestionError("upsc_advertisements_unverified")
            for ad in ads:
                number = re.fullmatch(r"(\d+)\s*-\s*(\d{4})", ad["advertisementNumber"])
                pdf = ad["pdfEnglishUrl"]
                if not number or f"/AdvtNo-{number[1]}-{number[2]}-" not in pdf:
                    raise IngestionError("upsc_number_conflict")
                # A changed file size or companion link can signal a replaced document
                # even when the English URL remains the same. This is listing evidence.
                key = f"{number[1]}/{number[2]}"
                ads_seen = self.window.setdefault("advertisements", {})
                if key in ads_seen:
                    raise IngestionError("duplicate_advertisement")
                companion = ad.get("pdfHindiUrl")
                if companion and companion != "$undefined" and (
                        companion != pdf.replace("-Engl", "-Hindi") or "-Engl" not in pdf):
                    self.errors.append("upsc_companion_conflict")
                    companion = None
                self.emit(ad["displayTitle"], pdf, listing=url,
                          published=datetime.strptime(ad["postingDate"], "%d/%m/%Y").date(),
                          apply=ad.get("applyOnline") if ad.get("applyOnline") ==
                          "https://upsconline.nic.in/" else None)
                ads_seen[key] = {"english": pdf.split("?")[0], "posted": ad["postingDate"],
                                 "hindi": companion.split("?")[0] if companion and companion != "$undefined" else None,
                                 "english_size": ad.get("size"), "hindi_size": ad.get("sizeHindi")}
            return
        rows = [r for r in page.css("tr") if r.css("td")]
        if not rows:
            raise IngestionError("upsc_exam_table_missing")
        for row in rows[:20]:
            cells = row.css("td")
            link = row.css_first("a[href]")
            if len(cells) != 4 or not link or not re.fullmatch(
                r"/active-examinations/[\w-]+/", link.attributes["href"]
            ):
                self.errors.append("upsc_exam_row_unverified")
                continue
            detail = urljoin(url, link.attributes["href"])
            self.window.setdefault("exams", {})[text(cells[0])] = {
                "number": text(cells[1]), "exam_date": text(cells[2]),
                "submission": text(cells[3]), "official_page": detail,
            }
            body = self.page(detail)
            pdf = next(embedded(body, "notificationUrl"), None)
            if not pdf or not pdf.startswith("https://www.upsc.gov.in/uploads/"):
                self.errors.append("upsc_exam_document_missing")
                continue
            title = f"{text(cells[0])} · {text(cells[1])}"
            app = next(embedded(body, "applicationUrl"), None)
            self.emit(title, pdf, listing=detail, apply=app if app == "https://upsconline.nic.in/" else None)
            for record in next(embedded(body, "notifications"), []):
                if record.get("url") != pdf and re.search(
                    r"corrigend|amend|extension|cancel|revis|withdraw", str(record.get("title")), re.I
                ):
                    self.emit(title + " · " + record["title"], record["url"], listing=detail)
        if len(rows) > 20:
            self.errors.append("upsc_exam_window_limit")


class APPSC(Feed, code="APPSC"):
    def collect(self, url, page):
        count = 0
        for link in page.css("a[href]"):
            href = link.attributes["href"].strip()
            if "/Documents/NotificationDocuments/" not in href or not href.lower().endswith(".pdf"):
                continue
            count += 1
            title = text(link) if url == self.notices_url else text(link.parent)
            if url != self.notices_url and not re.search(
                r"corrigend|errat|rectif|addend|extension|extend|withdraw|cancel|revis|amend|vacanc|application",
                title, re.I
            ):
                continue
            if (re.search(r"hall\s*ticket|selection list|result|answer key", title, re.I)
                    and classify_document_type(title) not in ("unsure", "corrigendum")):
                continue
            date = re.search(r"(?:dated\s*:\s*|published on\s+)(\d{2}/\d{2}/\d{4})", title, re.I)
            if count > 25 and not href.endswith("/NotificationDocuments/Errata_FSO_FBO.pdf"):
                self.window["outside_window"] = self.window.get("outside_window", 0) + 1
                continue
            self.emit(title, href, listing=url,
                      published=datetime.strptime(date[1], "%d/%m/%Y").date() if date else None)
        if not count:
            raise IngestionError("appsc_listing_unverified")


class IBPS(Feed, code="IBPS_CRP"):
    def collect(self, url, page):
        if url == self.notices_url:
            from recruitment.ingestion.sbi_registration import public_listings

            self.window["sbi_listings"] = public_listings(page)
            self.documents(url, page, "")
            return
        slug = url.rstrip("/").split("/")[-1].replace("regional-rural-bank", "rural-bank")
        cycles = list(dict.fromkeys(
            link.attributes["href"] for link in page.css("a[href]")
            if re.fullmatch(r"https://www\.ibps\.in/index\.php/" + slug + r"-[ivxl]+/",
                            link.attributes["href"])
        ))
        if not cycles:
            raise IngestionError("ibps_cycle_missing")
        for cycle in cycles[:2]:
            if not self.documents(cycle, self.page(cycle), cycle.split("/")[-2]):
                self.errors.append("ibps_cycle_documents_missing")

    def documents(self, url, page, cycle):
        count = 0
        for link in page.css("a[href]"):
            href = link.attributes["href"].strip()
            label = text(link)
            if (not label or not href.lower().endswith(".pdf")
                    or not re.search(r"notification|advertisement|corrigend|vacanc|extend|extension|"
                                     r"revision|cancel|withdraw|addendum|amendment", label, re.I)):
                continue
            count += 1
            match = re.match(r"(\d{1,2} [A-Z][a-z]{2} \d{4})\b", label)
            self.emit((cycle + " · " if cycle else "") + label, href, listing=url,
                      published=datetime.strptime(match[1], "%d %b %Y").date() if match else None)
        return count


class Railway(Feed, code="RRB_CEN"):
    def collect(self, url, page):
        routes = {}
        for anchor in page.css("a[href]"):
            href = anchor.attributes["href"]
            match = re.fullmatch(
                r"/getdata\?(?:cennum=(\d{2}/\d{4})&loc=bengaluru|loc=bengaluru&cenum=(\d{2}/\d{4}))"
                r"&category=(Notification|Corrigendum)", href)
            if match:
                routes.setdefault((match[1] or match[2], match[3]), href)
        if not routes:
            raise IngestionError("railway_listing_unverified")
        self.window["cen_routes"] = sorted(" ".join(k) for k in routes)
        for number, kind in sorted(routes, key=lambda k: (k[0][-4:], k[0]), reverse=True)[:8]:
            detail = urljoin(url, routes[number, kind])
            body = self.page(detail)
            links = [a for a in body.css("a[href]")
                     if urlsplit(a.attributes["href"]).path.lower().endswith(".pdf")]
            if not links or number not in text(body.body):
                self.errors.append("railway_document_access_unverified")
                continue
            for link in links:
                self.emit(f"CEN {number} · {kind} · {text(link)}", link.attributes["href"],
                          listing=detail)


class NorthEastern(Feed, code="RRC_NER"):
    def collect(self, url, page):
        routes = {}
        for link in page.css("a[href]"):
            path = link.attributes["href"]
            if not re.fullmatch(r"/offerings/vacancies/preview/\d+", path):
                continue
            label = text(link.parent.parent)
            if re.search(r"\bCEN\b|quota recruitment|level-1 recruitment|contract basis recruitment",
                         label, re.I):
                routes[urljoin(url, path)] = label
        if not routes:
            raise IngestionError("railway_index_unverified")
        self.window["sections"] = len(routes)
        for detail, category in list(routes.items())[:8]:
            body = self.page(detail)
            for row in body.css("tr"):
                cells = row.css("td")
                if len(cells) != 4:
                    continue
                title = text(cells[1])
                if not re.search(r"notification|corrigend|extension|addendum|withdraw|"
                                 r"cancellation|amendment|advertisement", title, re.I):
                    continue
                if (re.search(r"shortlisted|rejected|provisional|result|call letter|panel", title, re.I)
                        and classify_document_type(title) not in ("unsure", "corrigendum")):
                    continue
                documents = [a for a in cells[3].css("a[href]")
                             if a.attributes["href"].strip().lower().endswith(".pdf")]
                preferred = [a for a in documents if "english" in text(a).lower()]
                for link in preferred or documents:
                    href = link.attributes["href"].strip()
                    self.emit(category + " · " + title, href, listing=detail)
        if not self.items:
            raise IngestionError("railway_documents_unverified")


class Bank(Feed, code="SBI"):
    def collect(self, url, page):
        for link in page.css("a[href]"):
            href = link.attributes["href"]
            if document_path(self.source_code, urlsplit(href).path) and re.search(
                r"advertisement|corrigendum|extension|recruitment|vacanc", text(link), re.I
            ):
                self.emit(text(link), href)
        if not self.items:
            raise IngestionError("bank_listing_unverified")


class Baroda(Bank, code="BOB"):
    def collect(self, url, page):
        marker = re.search(r"\bvar\s+glblMasterCareerDetails\s*=\s*", page.html)
        if not marker:
            raise IngestionError("bank_listing_unverified")
        records, _ = json.JSONDecoder().raw_decode(page.html, marker.end())
        if not isinstance(records, list) or not records:
            raise IngestionError("bank_listing_unverified")
        details = {}
        for entry in records:
            target = entry.get("cta")
            if target and target.startswith(url + "/") and entry.get("prfile"):
                details.setdefault(target, entry["prfile"])
        if not details:
            raise IngestionError("bank_listing_unverified")
        self.window["bank_rows"] = len(records)
        self.window["unique_details"] = len(details)
        for detail, title in list(details.items())[:8]:
            if "/agency-for-specialised-monitoring-" in detail:
                # Procurement of agency services, not recruitment of individual candidates.
                self.window["agency_procurement"] = True
                continue
            if (urlsplit(detail).query or urlsplit(detail).fragment
                    or not re.fullmatch(r"[\w-]+", detail[len(url)+1:])):
                self.errors.append("bank_detail_unverified")
                continue
            body = self.page(detail)
            count = 0
            for link in body.css("a[href]"):
                href = link.attributes["href"].strip()
                if ("/india/career/" not in href.lower() or not href.lower().endswith(".pdf")
                        or not re.search(r"advertisement|corrigend|extension|notification|addend",
                                         text(link), re.I)):
                    continue
                self.emit(title + " · " + text(link), href, listing=detail)
                count += 1
            if not count:
                self.errors.append("bank_detail_missing_document")


class SSC(SSCScraper):
    source_name = REGISTRY["SSC_BOARD"].label
    source_code = "SSC_BOARD"
    notices_url = REGISTRY["SSC_BOARD"].listing

    def scrape(self):
        items = super().scrape()
        for item in items:
            item.source_code = self.source_code
        from recruitment.ingestion.ssc_departmental import URL

        if (any(i.pdf_url and i.pdf_url.endswith("/Addendum_StenoLDCE_26_24122026.pdf")
                for i in items) and not any(i.pdf_url == URL for i in items)):
            items.append(ScrapedItem(title="Notice of Grade C Stenographers LDCE 2026",
                                     url=URL, pdf_url=URL, source_code=self.source_code))
        return [i for i in items if i.pdf_url and i.pdf_url.startswith("https://ssc.gov.in/api/attachment/")
                and re.search(r"corrigend|addend|amend|withdraw|cancel|revised|extension|vacanc|"
                              r"recruitment|notice of|notification|application", i.title, re.I)]


FEEDS = (UPSC, SSC, Railway, NorthEastern, IBPS, Bank, Baroda, APPSC)
