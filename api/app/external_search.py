# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""SSRF-safe external municipal website search helpers for the AI Assistant."""
from __future__ import annotations

import logging
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .untrusted_text import wrap_untrusted

logger = logging.getLogger(__name__)

_MAX_SITES = 10
_MAX_FETCH_BYTES = 262144  # 256 KB per page
_FETCH_TIMEOUT_SEC = 4.5
_SEARCH_DEADLINE_SEC = 18.0
_MAX_SITE_FETCH_ATTEMPTS = 4
_MAX_PAGE_LINKS = 2000
_MAX_SITEMAP_ADDRESSES = 5000
_MAX_API_RESULTS = 20
_PARSE_CHUNK_CHARS = 16384
_SKIPPED_ELEMENTS = frozenset({"script", "style", "noscript", "svg", "nav", "footer"})
_USER_AGENT = "DocketHall-CivicAssistant/1.0"

_BLOCKED_HOSTS = frozenset({"localhost", "localhost.localdomain", "metadata.google.internal"})
_SKIP_ASSET_EXTS = (
    ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".css", ".js", ".zip", ".gz", ".tar", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".mp3", ".mp4", ".wav", ".avi",
)
_NAT64_WELL_KNOWN = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")
_UNTRUSTED_CLOSE_TAG_RE = re.compile(r"</\s*untrusted_document_content\s*>", re.IGNORECASE)
_UNTRUSTED_OPEN_TAG_RE = re.compile(r"<\s*untrusted_document_content\s*>", re.IGNORECASE)


def _is_skippable_asset_url(url: str) -> bool:
    path = (urllib.parse.urlparse(url).path or "").lower()
    return path.endswith(_SKIP_ASSET_EXTS)


def _neutralize_untrusted_tags(text: str) -> str:
    s = _UNTRUSTED_CLOSE_TAG_RE.sub("[/untrusted_document_content]", text)
    return _UNTRUSTED_OPEN_TAG_RE.sub("[untrusted_document_content]", s)


def _sanitize_title(raw_title: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f<>]", " ", raw_title or "")
    return re.sub(r"\s+", " ", cleaned).strip()[:200]


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv6Address):
        if ip in _NAT64_WELL_KNOWN or ip in _NAT64_LOCAL:
            return False
        if ip.sixtofour is not None:
            return _is_public_ip(str(ip.sixtofour))
        if ip.teredo is not None:
            client_ip, server_ip = ip.teredo
            return _is_public_ip(str(client_ip)) and _is_public_ip(str(server_ip))
    return bool(ip.is_global) and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def resolve_public_url(  # noqa: C901, PLR0912
    raw_url: str,
    *,
    resolve_dns: bool = True,
    strip_query: bool = False,
) -> tuple[str, str | None]:
    """Validate an external http(s) URL and return (normalized_url, pinned_public_ip)."""
    url = str(raw_url or "").strip()
    if not url:
        raise ValueError("URL cannot be empty")
    if "://" not in url:
        url = f"https://{url}"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL must not contain embedded credentials")
    host = (parsed.hostname or "").strip().rstrip(".").lower()
    if not host or host in _BLOCKED_HOSTS or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked or invalid host: {host or url}")
    pinned_ip: str | None = None
    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if not _is_public_ip(host):
            raise ValueError(f"Private or non-public IP address is not allowed: {host}")
        pinned_ip = host
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
        if "." not in host:
            raise ValueError(f"Invalid public hostname: {host}") from exc
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            except socket.gaierror as gerr:
                raise ValueError(f"Could not resolve hostname '{host}': {gerr}") from gerr
            if not infos:
                raise ValueError(f"Could not resolve hostname '{host}'") from exc
            for info in infos:
                addr = str(info[4][0])
                if not _is_public_ip(addr):
                    raise ValueError(f"Hostname '{host}' resolves to non-public IP {addr}") from exc
                if pinned_ip is None:
                    pinned_ip = addr

    clean_path = parsed.path or "/"
    norm_query = "" if strip_query else parsed.query
    norm_host = f"[{host}]" if ":" in host else host
    norm_netloc = f"{norm_host}:{parsed.port}" if parsed.port is not None else norm_host
    norm = urllib.parse.urlunparse((parsed.scheme.lower(), norm_netloc, clean_path, "", norm_query, ""))
    return norm, pinned_ip


def validate_public_url(raw_url: str, *, resolve_dns: bool = True, strip_query: bool = False) -> str:
    """Validate and normalize an external http(s) URL, rejecting private/local targets."""
    norm, _ = resolve_public_url(raw_url, resolve_dns=resolve_dns, strip_query=strip_query)
    return norm


def normalize_external_urls(raw_urls: list[str] | None, *, resolve_dns: bool = True) -> list[str]:
    """Validate, deduplicate, and cap the list of configured external website URLs."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in raw_urls or []:
        s = str(raw or "").strip()
        if not s:
            continue
        norm = validate_public_url(s, resolve_dns=resolve_dns)
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
        if len(out) >= _MAX_SITES:
            break
    return out


class _SSRFSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-validate and IP-pin every HTTP redirect target against SSRF rules and optional host allowlist."""

    def __init__(
        self,
        *,
        allowed_hosts: set[str] | None = None,
        max_redirects: int = 3,
        pinned_ips: dict[str, str] | None = None,
    ) -> None:
        self._allowed_hosts = allowed_hosts
        self._max_redirects = max(0, int(max_redirects))
        self._pinned_ips = pinned_ips if pinned_ips is not None else {}
        self._hops = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self._hops >= self._max_redirects:
            raise ValueError("Too many HTTP redirects")
        self._hops += 1
        abs_newurl = urllib.parse.urljoin(req.full_url, newurl) if req is not None else newurl
        safe_url, pinned_ip = resolve_public_url(abs_newurl, resolve_dns=True)
        host = (urllib.parse.urlparse(safe_url).hostname or "").lower()
        if self._allowed_hosts is not None and host not in self._allowed_hosts:
            raise ValueError(f"Redirect target host '{host}' is not allowed")
        if not pinned_ip:
            raise ValueError(f"Could not resolve redirect host '{host}'")
        self._pinned_ips[host] = pinned_ip
        return super().redirect_request(req, fp, code, msg, headers, abs_newurl)


def _build_pinned_opener(
    pinned_ips: dict[str, str],
    *,
    allowed_hosts: set[str] | None = None,
    max_redirects: int = 3,
) -> urllib.request.OpenerDirector:
    """Build an opener whose HTTP/HTTPS sockets connect strictly to validated pinned IPs."""

    class _PinnedHTTP(http.client.HTTPConnection):
        source_address: tuple[str, int] | None  # set by HTTPConnection; missing from its type stubs

        def connect(self):
            target = pinned_ips.get((self.host or "").lower())
            if not target:
                raise ValueError(f"Unvalidated host connection blocked: {self.host}")
            self.sock = socket.create_connection((target, self.port), self.timeout, self.source_address)

    class _PinnedHTTPS(http.client.HTTPSConnection):
        source_address: tuple[str, int] | None  # set by HTTPConnection; missing from its type stubs

        def connect(self):
            target = pinned_ips.get((self.host or "").lower())
            if not target:
                raise ValueError(f"Unvalidated host connection blocked: {self.host}")
            raw_sock = socket.create_connection((target, self.port), self.timeout, self.source_address)
            ctx = self._context if hasattr(self, "_context") else ssl.create_default_context()
            self.sock = ctx.wrap_socket(raw_sock, server_hostname=self.host)

    class _PinnedHTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(_PinnedHTTP, req)

    class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(_PinnedHTTPS, req)

    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _PinnedHTTPHandler(),
        _PinnedHTTPSHandler(),
        _SSRFSafeRedirectHandler(
            allowed_hosts=allowed_hosts,
            max_redirects=max_redirects,
            pinned_ips=pinned_ips,
        ),
    )


def ssrf_safe_urlopen(
    req_or_url,
    *,
    timeout: float = _FETCH_TIMEOUT_SEC,
    allowed_hosts: set[str] | None = None,
    max_redirects: int = 3,
):
    """Open an HTTP(S) request after validating & IP-pinning target URL and every redirect hop."""
    raw_url = req_or_url.full_url if isinstance(req_or_url, urllib.request.Request) else str(req_or_url)
    safe_url, pinned_ip = resolve_public_url(raw_url, resolve_dns=True)
    host = (urllib.parse.urlparse(safe_url).hostname or "").lower()
    if allowed_hosts is not None and host not in allowed_hosts:
        raise ValueError(f"Target host '{host}' is not allowed")
    if not pinned_ip:
        raise ValueError(f"Could not resolve target host '{host}'")
    pinned_ips: dict[str, str] = {host: pinned_ip}
    opener = _build_pinned_opener(
        pinned_ips,
        allowed_hosts=allowed_hosts,
        max_redirects=max_redirects,
    )
    return opener.open(req_or_url, timeout=timeout)


def read_bounded_bytes(resp, max_bytes: int = _MAX_FETCH_BYTES) -> bytes:
    """Read at most *max_bytes* from an HTTP response object, raising ValueError if exceeded."""
    chunk_size = min(65536, max_bytes + 1)
    buf = bytearray()
    while len(buf) <= max_bytes:
        chunk = resp.read(min(chunk_size, max_bytes + 1 - len(buf)))
        if not chunk:
            break
        buf.extend(chunk)
    if len(buf) > max_bytes:
        raise ValueError(f"Response body exceeded maximum allowed size ({max_bytes} bytes)")
    return bytes(buf)


def _fetch_text(url: str, *, allowed_hosts: set[str]) -> tuple[str, str]:
    """Fetch URL if its host is in allowed_hosts and resolves to a public IP."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() not in ("http", "https") or host not in allowed_hosts:
        return "", ""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "text/html,application/json,application/xml;q=0.9,*/*;q=0.8"})
    with ssrf_safe_urlopen(req, timeout=_FETCH_TIMEOUT_SEC, allowed_hosts=allowed_hosts, max_redirects=3) as resp:
        final_host = (urllib.parse.urlparse(resp.geturl()).hostname or "").lower()
        if final_host not in allowed_hosts:
            return "", ""
        ctype = (resp.headers.get("Content-Type") or "").lower()
        data = read_bounded_bytes(resp, _MAX_FETCH_BYTES)
    return data.decode("utf-8", errors="replace"), ctype


class _PageReader(HTMLParser):
    """One pass over a page: its title, its text, and its links.

    An element is left out, or counts as the title or main part, only if it is closed, so a page
    with a missing end tag keeps its text.
    """

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.links: list[tuple[str, str]] = []  # (href, link text)
        self._parts: list[str] = []
        self._skipping: tuple[str, int] | None = None  # the open element, and where its text starts
        self._title_start: int | None = None
        self._link: tuple[str, int] | None = None  # the open link's href, and where its text starts
        self._main_start: int | None = None  # positions in links
        self._main_end: int | None = None

    @property
    def text(self) -> str:
        return " ".join("".join(self._parts).split())

    @property
    def main_links(self) -> list[tuple[str, str]]:
        return self.links if self._main_end is None else self.links[self._main_start:self._main_end]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._parts.append(" ")
        if tag in _SKIPPED_ELEMENTS and self._skipping is None:
            self._skipping = (tag, len(self._parts))
        elif tag == "title" and not self.title:
            self._title_start = len(self._parts)
        elif tag == "main" and self._main_start is None:
            self._main_start = len(self.links)
        elif tag == "a":
            self._end_link()
            href = (dict(attrs).get("href") or "").strip()
            if href and "#" not in href:
                self._link = (href, len(self._parts))

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._title_start is not None:
            self.title = " ".join("".join(self._parts[self._title_start:]).split())
            self._title_start = None
        elif tag == "main" and self._main_start is not None and self._main_end is None:
            self._end_link()
            self._main_end = len(self.links)
        elif tag == "a":
            self._end_link()
        if self._skipping and tag == self._skipping[0]:
            del self._parts[self._skipping[1]:]
            self._skipping = None
        self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def _end_link(self) -> None:
        if self._link and len(self.links) < _MAX_PAGE_LINKS:
            href, start = self._link
            self.links.append((href, "".join(self._parts[start:]).strip()))
        self._link = None


def _read_page(raw_html: str, deadline: float | None = None) -> _PageReader:
    """Read a page, stopping with what has been read so far if the deadline passes."""
    reader = _PageReader()
    for start in range(0, len(raw_html), _PARSE_CHUNK_CHARS):
        if deadline is not None and time.monotonic() >= deadline:
            return reader
        reader.feed(raw_html[start:start + _PARSE_CHUNK_CHARS])
    reader.close()
    return reader


def html_to_text(raw_html: str, deadline: float | None = None) -> tuple[str, str]:
    """Extract (title, clean_text) from an HTML document."""
    page = _read_page(raw_html, deadline)
    return page.title, page.text


def extract_excerpt(text: str, terms: list[str], max_len: int = 1600) -> str:
    """Return a relevant excerpt around the first matching search term."""
    if not text:
        return ""
    lower = text.lower()
    best_idx = -1
    for t in terms:
        idx = lower.find(t.lower())
        if idx != -1 and (best_idx == -1 or idx < best_idx):
            best_idx = idx
    if best_idx == -1:
        return text[:max_len]
    start = max(0, best_idx - 250)
    end = min(len(text), start + max_len)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return snippet


def _score_text(text: str, terms: list[str]) -> int:
    lower = text.lower()
    return sum(lower.count(t.lower()) for t in terms if t)


def search_external_websites(query: str, configured_urls: list[str], site_filter: str = "") -> dict:  # noqa: C901, PLR0912, PLR0915
    """Search configured external websites using WordPress REST search + link/sitemap crawling."""
    terms = [t for t in re.findall(r"[A-Za-z0-9]{2,}", query or "") if t.lower() not in {"the", "and", "for", "what", "when", "where", "how", "are", "with"}][:8]
    if not terms:
        terms = [query.strip()] if query.strip() else []
    if not terms:
        return {"ok": False, "error": "Search query is required"}

    targets = configured_urls
    if site_filter.strip():
        flt = site_filter.strip().lower()
        matched = [u for u in configured_urls if flt in u.lower()]
        if matched:
            targets = matched

    results: list[dict] = []
    errors: list[str] = []
    deadline = time.monotonic() + _SEARCH_DEADLINE_SEC

    for base_url in targets[:5]:
        if time.monotonic() >= deadline:
            break
        parsed_base = urllib.parse.urlparse(base_url)
        base_host = (parsed_base.hostname or "").lower()
        allowed_hosts = {base_host}
        if base_host.startswith("www."):
            allowed_hosts.add(base_host[4:])
        else:
            allowed_hosts.add(f"www.{base_host}")

        base_origin = f"{parsed_base.scheme}://{parsed_base.netloc}"
        candidate_urls: list[str] = []

        # 1. Fast-path: WordPress REST search API (common on municipal sites)
        try:
            wp_url = f"{base_origin}/wp-json/wp/v2/search?search={urllib.parse.quote_plus(' '.join(terms[:4]))}&per_page=4"
            wp_raw, wp_ctype = _fetch_text(wp_url, allowed_hosts=allowed_hosts)
            if "json" in wp_ctype and wp_raw.strip().startswith("["):
                for item in json.loads(wp_raw)[:_MAX_API_RESULTS]:
                    u = str(item.get("url") or "").strip()
                    if u and not _is_skippable_asset_url(u) and u not in candidate_urls:
                        candidate_urls.append(u)
        except Exception:
            logger.debug("Site search API not usable", exc_info=True)

        # 1b. WordPress / standard HTML site search (/?s=...)
        if time.monotonic() < deadline:
            try:
                search_url = f"{base_origin}/?s={urllib.parse.quote_plus(' '.join(terms[:4]))}"
                s_html, s_ctype = _fetch_text(search_url, allowed_hosts=allowed_hosts)
                if s_html and ("html" in s_ctype or "<html" in s_html[:400].lower()):
                    for href, _ in _read_page(s_html, deadline).main_links:
                        abs_url = urllib.parse.urljoin(base_url, href)
                        p = urllib.parse.urlparse(abs_url)
                        if p.scheme.lower() not in ("http", "https") or (p.hostname or "").lower() not in allowed_hosts:
                            continue
                        if p.query and "s=" in p.query:
                            continue
                        if _is_skippable_asset_url(abs_url):
                            continue
                        norm_u = urllib.parse.urlunparse((p.scheme.lower(), p.netloc, p.path or "/", "", p.query, ""))
                        if norm_u != base_url and norm_u not in candidate_urls:
                            candidate_urls.append(norm_u)
                        if len(candidate_urls) >= 5:
                            break
            except Exception:
                logger.debug("Could not read links from the site", exc_info=True)

        # 1c. Sitemap discovery (/wp-sitemap-posts-page-1.xml, /sitemap.xml)
        for sm_path in ("/wp-sitemap-posts-page-1.xml", "/sitemap.xml"):
            if len(candidate_urls) >= 8 or time.monotonic() >= deadline:
                break
            try:
                sm_xml, _ = _fetch_text(f"{base_origin}{sm_path}", allowed_hosts=allowed_hosts)
                if sm_xml and "<loc>" in sm_xml:
                    scored_locs: list[tuple[int, str]] = []
                    for entry in sm_xml.split("<loc>", _MAX_SITEMAP_ADDRESSES + 1)[1:_MAX_SITEMAP_ADDRESSES + 1]:
                        loc, closed, _ = entry.partition("</loc>")
                        if not closed:
                            continue
                        u = html.unescape(loc.strip())
                        p = urllib.parse.urlparse(u)
                        if (p.hostname or "").lower() not in allowed_hosts or _is_skippable_asset_url(u) or u in candidate_urls:
                            continue
                        sc = _score_text(u, terms)
                        if sc > 0:
                            scored_locs.append((sc, u))
                    scored_locs.sort(key=lambda x: x[0], reverse=True)
                    for _, u in scored_locs[:4]:
                        if u not in candidate_urls:
                            candidate_urls.append(u)
                    break
            except Exception:
                logger.debug("Could not read the sitemap", exc_info=True)

        # 2. Homepage link discovery (always include base_url too)
        if base_url not in candidate_urls:
            candidate_urls.append(base_url)
        if time.monotonic() < deadline:
            try:
                home_html, _ = _fetch_text(base_url, allowed_hosts=allowed_hosts)
                if home_html:
                    scored_links: list[tuple[int, str]] = []
                    seen_links: set[str] = set(candidate_urls)
                    for href, anchor in _read_page(home_html, deadline).links:
                        abs_url = urllib.parse.urljoin(base_url, href)
                        p = urllib.parse.urlparse(abs_url)
                        if p.scheme.lower() not in ("http", "https") or (p.hostname or "").lower() not in allowed_hosts:
                            continue
                        if _is_skippable_asset_url(abs_url):
                            continue
                        norm_u = urllib.parse.urlunparse((p.scheme.lower(), p.netloc, p.path or "/", "", p.query, ""))
                        if norm_u in seen_links:
                            continue
                        seen_links.add(norm_u)
                        sc = _score_text(f"{norm_u} {anchor}", terms)
                        if sc > 0:
                            scored_links.append((sc, norm_u))
                    scored_links.sort(key=lambda x: x[0], reverse=True)
                    for _, u in scored_links[:4]:
                        candidate_urls.append(u)
            except Exception:
                logger.debug("Could not search the site", exc_info=True)
                errors.append(f"{base_url} could not be read")

        # 3. Fetch top candidate pages and extract relevant excerpts
        attempts = 0
        for page_url in candidate_urls:
            if attempts >= _MAX_SITE_FETCH_ATTEMPTS or time.monotonic() >= deadline:
                break
            attempts += 1
            try:
                body, ctype = _fetch_text(page_url, allowed_hosts=allowed_hosts)
                if not body or ("html" not in ctype and "text" not in ctype and "<html" not in body[:400].lower()):
                    continue
                title, text = html_to_text(body, deadline)
                score = _score_text(f"{title} {text}", terms)
                if score > 0 or page_url == base_url:
                    excerpt = _neutralize_untrusted_tags(extract_excerpt(text, terms))
                    clean_title = _sanitize_title(title) or page_url
                    results.append({
                        "site": base_url,
                        "url": page_url,
                        "title": wrap_untrusted(clean_title),
                        "score": score,
                        "excerpt": f"<untrusted_document_content>\n{excerpt}\n</untrusted_document_content>",
                    })
            except Exception:
                logger.debug("Could not read a page", exc_info=True)
                continue

    results.sort(key=lambda r: r["score"], reverse=True)
    return {
        "ok": True,
        "query": query,
        "searched_sites": targets[:5],
        "results": results[:6],
        "errors": errors[:3] if not results else [],
    }
