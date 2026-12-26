"""Supplementary UPSC advertisement discovery. Never treat a feed item as a PDF."""
from datetime import datetime
from hashlib import sha256
import re
from xml.etree import ElementTree

from recruitment.ingestion.http import IngestionError, SafeHTTPClient


URL = "https://cms.upsc.gov.in/rss-feed/"


def reconcile(sources, feed):
    """Compare current publisher links, without elevating listings to document evidence."""
    rows = [row for row in sources if row.get("source") == "UPSC_FEED"]
    cms = {}
    if len(rows) == 1 and rows[0].get("status") in {"partial", "success"}:
        window = rows[0].get("listing_window", {})
        cms = {key: ad["english"] for key, ad in window.get("advertisements", {}).items()
               if ad.get("english")}
    rss = {}
    if feed.get("status") == "listing_only" and feed.get("url") == URL:
        for title, link in feed.get("advertisements", {}).items():
            match = re.fullmatch(r"Advertisement No\. (\d+) - (\d{4})", title)
            if match:
                rss[f"{match[1]}/{match[2]}"] = link
    shared = cms.keys() & rss.keys()
    return {"matched": sorted(k for k in shared if cms[k] == rss[k]),
            "conflicts": sorted(k for k in shared if cms[k] != rss[k]),
            "cms_only": sorted(cms.keys() - rss.keys()), "rss_only": sorted(rss.keys() - cms.keys())}


def parse(content):
    text = content.decode("utf-8-sig")
    if "<!" in text:
        raise ValueError("Unsupported XML declaration")
    root = ElementTree.fromstring(text)
    channel = root.find("channel")
    if (root.tag != "rss" or channel is None or channel.findtext("title") != "Union Public Service Commission"
            or channel.findtext("link") != "https://cms.upsc.gov.in/"):
        raise ValueError("Unverified publisher")
    ads = {}
    for item in channel.findall("item"):
        link = item.findtext("link")
        guid = item.findtext("guid")
        if not link and not guid and item.findtext("pubDate") == "Thu, 01 Jan 1970 00:00:00 +0000":
            continue
        match = re.fullmatch(
            r"https://www\.upsc\.gov\.in/uploads/(\d{4})/(\d{2})/AdvtNo-(\d+)-(\d{4})-Engl-(\d{6})\.pdf",
            link or "")
        if not match or len(item.findall("link")) != 1:
            raise ValueError("Unverified document")
        year, month, number, cycle, stamp = match.groups()
        issued = datetime.strptime(stamp, "%d%m%y").date()
        if (issued.strftime("%Y%m") != year + month or guid != f"Advertisement No. {number} - {cycle}"
                or item.findtext("description") != guid or guid in ads):
            raise ValueError("Unverified advertisement")
        ads[guid] = link
    if not ads:
        raise ValueError("Empty feed")
    return ads


def observe(client_factory=SafeHTTPClient):
    try:
        with client_factory() as client:
            response = client.get(URL, max_bytes=256 * 1024)
            if str(response.url) != URL or response.status_code != 200:
                raise ValueError("Feed origin changed")
            return {"status": "listing_only", "url": URL, "advertisements": parse(response.content),
                    "sha256": sha256(response.content).hexdigest()}
    except (IngestionError, ElementTree.ParseError, ValueError) as exc:
        return {"status": "unavailable", "reason": getattr(exc, "code", "invalid_feed")}
