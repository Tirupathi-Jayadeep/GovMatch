"""Bounded, robots-aware official reads, including SSC's public candidate search."""

import ipaddress
import socket
import ssl
import time
from fnmatch import fnmatchcase
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
from django.conf import settings
from django.core.exceptions import ValidationError

from recruitment.validators import validate_official_url

USER_AGENT = "GovMatch-Ingestion-Bot/1.0 (+https://govmatch.gov.in/bot)"


class IngestionError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def canonical_url(url):
    try:
        validate_official_url(url)
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.port not in (None, 443):
            raise ValueError
        return urlunsplit(("https", parsed.hostname.lower(), parsed.path or "/", parsed.query, ""))
    except (ValidationError, ValueError) as exc:
        raise IngestionError("unsafe_url") from exc


class RobotsPolicy(RobotFileParser):
    """Keep stdlib denials and enforce wildcard and end-anchored exclusions."""

    def can_fetch(self, useragent, url):
        if not super().can_fetch(useragent, url):
            return False
        parts = urlsplit(url)
        path = unquote(parts.path or "/")
        targets = (path, path + "?" + unquote(parts.query)) if parts.query else (path,)
        for entry in [*self.entries, self.default_entry]:
            if not entry or not entry.applies_to(useragent):
                continue
            for rule in entry.rulelines:
                pattern = unquote(rule.path)
                if rule.allowance or not pattern:
                    continue
                pattern = pattern[:-1] if pattern.endswith("$") else pattern + "*"
                pattern = pattern.replace("[", "[[]").replace("?", "[?]")
                if any(fnmatchcase(target, pattern) for target in targets):
                    return False
        return True


class SafeHTTPClient:
    def __init__(self, *, transport=None, resolver=None, pause=None):
        self.errors = []
        self.blocked = False
        self.resolver = resolver or socket.getaddrinfo
        self.pause = pause or time.sleep
        self.robots = {}
        self.last_request = {}
        self.requests = 0
        self.client = httpx.Client(
            timeout=httpx.Timeout(settings.INGESTION_TIMEOUT, connect=10),
            verify=ssl.create_default_context(),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            headers={"User-Agent": USER_AGENT},
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.client.close()

    def _public_host(self, hostname):
        try:
            for attempt in range(settings.INGESTION_RETRIES + 1):
                try:
                    addresses = self.resolver(hostname, 443, type=socket.SOCK_STREAM)
                    break
                except socket.gaierror as exc:
                    if exc.errno != socket.EAI_AGAIN or attempt >= settings.INGESTION_RETRIES:
                        raise
                    self.pause(2**attempt)
            if not addresses or any(
                not ipaddress.ip_address(row[4][0]).is_global for row in addresses
            ):
                raise IngestionError("unsafe_address")
        except (OSError, ValueError) as exc:
            raise IngestionError("dns_failed") from exc

    def ssc_region(self, advertisement, region, page):
        """Submit the read-only candidate search with its public page size."""
        import re

        if (not all(isinstance(s, str) and re.fullmatch("[a-z0-9]{8,32}", s)
                    for s in (advertisement, region))
                or type(page) is not int or not 1 <= page <= 50):
            raise IngestionError("invalid_ssc_query")
        url = ("https://ssc.gov.in/api/ro-nodal/15.1/fetchCandidatePostDetailsFilter"
               f"?page={page}&limit=10&searchQuery=&orderBy=DESC")
        return self._fetch(url, max_bytes=1024 * 1024, check_robots=True, candidate_search={
            "postCode": "", "isActive": True, "regionId": region, "advertisementId": advertisement,
        })

    def _fetch(self, url, *, max_bytes, check_robots, candidate_search=None):
        for redirect in range(5):
            url = canonical_url(url)
            parsed = urlsplit(url)
            self._public_host(parsed.hostname)
            if check_robots and not self.robots_allowed(url):
                self.blocked = True
                raise IngestionError("robots_denied")
            delay = settings.INGESTION_CRAWL_DELAY
            policy = self.robots.get(parsed.netloc)
            if isinstance(policy, RobotFileParser):
                delay = max(delay, policy.crawl_delay(USER_AGENT) or policy.crawl_delay("*") or 0)
                rate = policy.request_rate(USER_AGENT) or policy.request_rate("*")
                if rate and rate.requests:
                    delay = max(delay, rate.seconds / rate.requests)
            if delay > 30:
                raise IngestionError("source_delay_exceeds_budget")
            elapsed = time.monotonic() - self.last_request.get(parsed.netloc, 0)
            if elapsed < delay:
                self.pause(delay - elapsed)
            response = None
            for attempt in range(settings.INGESTION_RETRIES + 1):
                self.requests += 1
                if self.requests > 100:
                    raise IngestionError("request_budget_exceeded")
                try:
                    self.last_request[parsed.netloc] = time.monotonic()
                    method = "POST" if candidate_search is not None else "GET"
                    with self.client.stream(method, url, json=candidate_search) as stream:
                        if stream.status_code in (429, 502, 503, 504):
                            if attempt == settings.INGESTION_RETRIES:
                                raise IngestionError("retry_exhausted")
                            retry_after = stream.headers.get("retry-after", "")
                            delay = int(retry_after) if retry_after.isdigit() else 2**attempt
                            if delay > 30 or retry_after and not retry_after.isdigit():
                                raise IngestionError("retry_later")
                            self.pause(max(delay, settings.INGESTION_CRAWL_DELAY))
                            continue
                        length = stream.headers.get("content-length")
                        if length and (not length.isdigit() or int(length) > max_bytes):
                            raise IngestionError("response_too_large")
                        content = bytearray()
                        for chunk in stream.iter_bytes(chunk_size=64 * 1024):
                            content.extend(chunk)
                            if len(content) > max_bytes:
                                raise IngestionError("response_too_large")
                        # iter_bytes has already decoded the wire representation.
                        headers = stream.headers.copy()
                        headers.pop("content-encoding", None)
                        if stream.status_code != 204:
                            headers.pop("transfer-encoding", None)
                            headers["content-length"] = str(len(content))
                        response = httpx.Response(
                            stream.status_code,
                            headers=headers,
                            content=bytes(content),
                            request=stream.request,
                        )
                    break
                except httpx.RequestError as exc:
                    if attempt == settings.INGESTION_RETRIES:
                        raise IngestionError("network_failed") from exc
                    self.pause(max(2**attempt, settings.INGESTION_CRAWL_DELAY))
            if response is None:
                raise IngestionError("network_failed")
            if response.status_code in (301, 302, 303, 307, 308):
                if candidate_search is not None:
                    raise IngestionError("invalid_redirect")
                if not response.headers.get("location") or redirect == 4:
                    raise IngestionError("invalid_redirect")
                url = urljoin(url, response.headers["location"])
                continue
            if check_robots and response.status_code >= 400:
                if response.status_code == 404:
                    raise IngestionError("http_not_found")
                raise IngestionError(
                    "access_denied" if response.status_code in (401, 403) else "http_failed"
                )
            if check_robots and any(
                marker in response.content.lower()
                for marker in (b"verify you are human", b"cf-chl-", b"g-recaptcha", b"h-captcha",
                               b"<title>request rejected</title>")
            ):
                raise IngestionError("access_control_detected")
            return response
        raise IngestionError("invalid_redirect")

    def robots_allowed(self, url):
        url = canonical_url(url)
        parsed = urlsplit(url)
        if parsed.netloc not in self.robots:
            try:
                response = self._fetch(
                    f"https://{parsed.netloc}/robots.txt", max_bytes=256 * 1024, check_robots=False
                )
                if response.status_code == 204:
                    # AP district portals may explicitly return no content. Do
                    # not generalize to redirects, ambiguous headers or errors.
                    if (
                        not parsed.hostname.endswith(".ap.gov.in")
                        or str(response.url) != f"https://{parsed.netloc}/robots.txt"
                        or response.content or any(
                            name in response.headers for name in (
                                "location", "content-length", "transfer-encoding",
                                "retry-after", "www-authenticate",
                            )
                        )
                    ):
                        raise IngestionError("robots_unavailable")
                    policy = True
                elif response.status_code == 404:
                    policy = True
                elif response.status_code == 200:
                    # Some authorities return a rejection or sign-in page with HTTP 200.
                    # RobotFileParser treats arbitrary HTML as an empty allow policy.
                    body = response.content.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
                    missing = (
                        parsed.hostname == "cms.upsc.gov.in"
                        and str(response.url) == "https://cms.upsc.gov.in/robots.txt"
                        and b"<title>page not found | upsc</title>" in body
                        and not any(marker in body for marker in (
                            b"user-agent", b"disallow", b"challenge", b"captcha", b"denied",
                            b"rejected", b"verify you are human", b"refresh", b"sign in",
                        ))
                    )
                    if not missing and (body.startswith(b"<") or b"<html" in body or b"<title>" in body
                            or b"verify you are human" in body):
                        raise IngestionError("robots_non_policy_response")
                    policy = RobotsPolicy()
                    policy.parse(response.text.splitlines())
                else:
                    raise IngestionError("robots_unavailable")
                self.robots[parsed.netloc] = policy
            except IngestionError as exc:
                self.errors.append(exc.code)
                self.errors.append("robots_unavailable")
                self.robots[parsed.netloc] = False
        policy = self.robots[parsed.netloc]
        allowed = policy if isinstance(policy, bool) else policy.can_fetch(USER_AGENT, url)
        if not allowed:
            self.blocked = True
        return allowed

    def get(self, url, headers=None, *, max_bytes=5 * 1024 * 1024):
        # Caller headers cannot replace the honest User-Agent or introduce credentials.
        try:
            return self._fetch(url, max_bytes=max_bytes, check_robots=True)
        except IngestionError as exc:
            self.errors.append(exc.code)
            raise
