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

"""Municipal Codification module: recursive City Code tree, revisions, OCR/PDF/URL/ZIP bulk import, & reader."""
"""Municipal Codification bulk import: URL/HTML/ZIP/PDF scraping, preview, and commit."""
from html.parser import HTMLParser
import io
import ipaddress
import os
import re
import socket
from urllib.parse import unquote, urljoin, urlparse
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth import require_permission
from ..codification_parser import (
    infer_section_info_from_filename,
)
from .schema import (
    MAX_CODE_PDF_BYTES,
    MAX_HTML_BYTES,
    MAX_ZIP_FILES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
)

router = APIRouter()



def _resolve_public_ip(host: str, port: int) -> str | None:
    def _is_public_ip(ip_obj) -> bool:
        if getattr(ip_obj, "ipv4_mapped", None):
            ip_obj = ip_obj.ipv4_mapped
        return not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        )

    try:
        ip_obj = ipaddress.ip_address(host)
        return str(ip_obj) if _is_public_ip(ip_obj) else None
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return None
    if not infos:
        return None
    chosen: str | None = None
    for _, _, _, _, sockaddr in infos:
        addr = sockaddr[0]
        try:
            ip_obj = ipaddress.ip_address(addr)
        except ValueError:
            return None
        if not _is_public_ip(ip_obj):
            return None
        if chosen is None:
            chosen = addr
    return chosen


def _is_safe_public_http_url(url: str) -> bool:
    try:
        parsed = urlparse((url or "").strip())
    except Exception:
        return False
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    return _resolve_public_ip(host, port) is not None


class _PdfLinkHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.page_title_parts: list[str] = []
        self.in_anchor = False
        self.cur_href = ""
        self.cur_type = ""
        self.cur_text_parts: list[str] = []
        self.links: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = True
        elif t == "a":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if "href" in attr_map:
                self.in_anchor = True
                self.cur_href = attr_map["href"]
                self.cur_type = attr_map.get("type", "")
                self.cur_text_parts = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.page_title_parts.append(data)
        if self.in_anchor:
            self.cur_text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "a" and self.in_anchor:
            self.in_anchor = False
            label = re.sub(r"\s+", " ", "".join(self.cur_text_parts)).strip()
            self.links.append((self.cur_href.strip(), self.cur_type.strip(), label))


def extract_pdf_links_from_html(html: str, base_url: str) -> tuple[str, list[dict]]:
    """Extract deduplicated PDF links & inferred metadata from municipal webpage HTML."""
    parser = _PdfLinkHTMLParser()
    parser.feed(html or "")
    parser.close()
    page_title = re.sub(r"\s+", " ", "".join(parser.page_title_parts)).strip()

    items: list[dict] = []
    seen_urls: set[str] = set()
    for href, type_attr, label in parser.links:
        if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
            continue
        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            continue
        # Strip fragment while keeping query params if any
        clean_url = parsed._replace(fragment="").geturl()
        is_pdf_path = parsed.path.lower().endswith(".pdf") or "pdf" in type_attr.lower()
        if not is_pdf_path or clean_url in seen_urls:
            continue
        seen_urls.add(clean_url)
        fname = unquote(os.path.basename(parsed.path)) or "document.pdf"
        info = infer_section_info_from_filename(fname)
        title = info["title"] or label or fname.rsplit(".", 1)[0]
        if label and (not info["title"] or info["title"].lower() == fname.rsplit(".", 1)[0].lower()):
            title = label
        items.append({
            "url": clean_url,
            "filename": fname,
            "link_text": label,
            "chapter_prefix": info["chapter_prefix"] or "General",
            "section_number": info["section_number"] or "",
            "title": title,
        })
    return (page_title, items)


def _open_public_url(url: str, max_bytes: int, timeout: int = 25) -> tuple[str, bytes]:
    import http.client
    import ssl
    import urllib.request

    def _pinned_opener(pinned_host: str, pinned_ip: str):
        class _PinnedHTTP(http.client.HTTPConnection):
            def connect(self):
                target = pinned_ip if (self.host or "").lower() == pinned_host else self.host
                self.sock = socket.create_connection((target, self.port), self.timeout, self.source_address)

        class _PinnedHTTPS(http.client.HTTPSConnection):
            def connect(self):
                target = pinned_ip if (self.host or "").lower() == pinned_host else self.host
                raw_sock = socket.create_connection((target, self.port), self.timeout, self.source_address)
                ctx = self._context if hasattr(self, "_context") else ssl.create_default_context()
                self.sock = ctx.wrap_socket(raw_sock, server_hostname=self.host)

        class _PinnedHTTPHandler(urllib.request.HTTPHandler):
            def http_open(self, req):
                return self.do_open(_PinnedHTTP, req)

        class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
            def https_open(self, req):
                return self.do_open(_PinnedHTTPS, req)

        class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if not _is_safe_public_http_url(newurl):
                    raise ValueError("Redirect target must resolve to a public HTTP/HTTPS address")
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        return urllib.request.build_opener(_PinnedHTTPHandler(), _PinnedHTTPSHandler(), _SafeRedirectHandler())

    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must resolve to a public HTTP/HTTPS address")
    host = parsed.hostname.lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise ValueError("URL must resolve to a public HTTP/HTTPS address")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    pinned_ip = _resolve_public_ip(host, port)
    if not pinned_ip:
        raise ValueError("URL must resolve to a public HTTP/HTTPS address")
    opener = _pinned_opener(host, pinned_ip)
    req = urllib.request.Request(url, headers={"User-Agent": "DocketHall-Codification/1.0"})
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl() or url
        if not _is_safe_public_http_url(final_url):
            raise ValueError("Final URL must resolve to a public HTTP/HTTPS address")
        raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("Downloaded resource exceeds size limit")
    return (final_url, raw)


def _fetch_public_pdf_bytes(url: str) -> bytes:
    _, raw = _open_public_url(url, MAX_CODE_PDF_BYTES, timeout=25)
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Downloaded resource is not a valid PDF")
    return raw


def _fetch_public_html(url: str) -> tuple[str, str]:
    final_url, raw = _open_public_url(url, MAX_HTML_BYTES, timeout=15)
    return (final_url, raw.decode("utf-8", errors="replace"))


def _unpack_pdf_zip(raw: bytes, zip_name: str, warnings: list[str]) -> list[tuple[str, bytes]]:
    """Safely extract valid PDF entries from an uploaded .zip archive."""
    out: list[tuple[str, bytes]] = []
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        warnings.append(f"{zip_name}: skipped (not a valid .zip archive)")
        return out

    total_bytes = 0
    with zf:
        for info in sorted(zf.infolist(), key=lambda i: i.filename.lower()):
            if info.is_dir():
                continue
            parts = [p for p in info.filename.replace("\\", "/").split("/") if p]
            if not parts or any(p == "__MACOSX" or p.startswith(".") for p in parts):
                continue
            base = parts[-1]
            if not base.lower().endswith(".pdf"):
                continue
            if len(out) >= MAX_ZIP_FILES:
                warnings.append(f"{zip_name}: capped at {MAX_ZIP_FILES} PDFs per archive")
                break
            if info.file_size > MAX_CODE_PDF_BYTES or total_bytes + info.file_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                warnings.append(f"{zip_name}/{base}: skipped (exceeds zip extraction size limit)")
                continue
            with zf.open(info, "r") as fh:
                data = fh.read(MAX_CODE_PDF_BYTES + 1)
            if len(data) > MAX_CODE_PDF_BYTES or total_bytes + len(data) > MAX_ZIP_UNCOMPRESSED_BYTES:
                warnings.append(f"{zip_name}/{base}: skipped (exceeds size limit)")
                continue
            if not data.startswith(b"%PDF-"):
                warnings.append(f"{zip_name}/{base}: skipped (not a valid PDF)")
                continue
            total_bytes += len(data)
            out.append((base, data))
    return out




class DiscoverUrlsIn(BaseModel):
    page_url: str = ""
    urls_text: str = ""


def _discover_urls_worker(body: DiscoverUrlsIn) -> dict:
    page_title = ""
    items: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    page_u = (body.page_url or "").strip()
    if page_u:
        if not _is_safe_public_http_url(page_u):
            raise ValueError("Webpage URL must resolve to a public HTTP/HTTPS address")
        final_url, html = _fetch_public_html(page_u)
        page_title, discovered = extract_pdf_links_from_html(html, final_url)
        for it in discovered:
            if it["url"] not in seen:
                seen.add(it["url"])
                items.append(it)

    for raw_ln in (body.urls_text or "").splitlines():
        u = raw_ln.strip()
        if not u:
            continue
        if not _is_safe_public_http_url(u):
            warnings.append(f"Skipped disallowed or invalid URL: {u}")
            continue
        if u in seen:
            continue
        seen.add(u)
        parsed = urlparse(u)
        fname = unquote(os.path.basename(parsed.path)) or "document.pdf"
        info = infer_section_info_from_filename(fname)
        items.append({
            "url": u,
            "filename": fname,
            "link_text": "",
            "chapter_prefix": info["chapter_prefix"] or "General",
            "section_number": info["section_number"] or "",
            "title": info["title"] or fname.rsplit(".", 1)[0],
        })

    return {"page_title": page_title, "items": items, "warnings": warnings}


@router.post("/discover-urls")
async def discover_code_pdf_urls(
    body: DiscoverUrlsIn,
    _: dict = Depends(require_permission("codification.manage")),
):
    from ..auth import require_not_demo_mode
    require_not_demo_mode("External URL discovery")
    if not (body.page_url or "").strip() and not (body.urls_text or "").strip():
        raise HTTPException(status_code=400, detail="Enter a webpage URL or paste PDF URLs")
    try:
        return await run_in_threadpool(_discover_urls_worker, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        import logging
        logging.getLogger(__name__).warning("URL discovery scan failed", exc_info=True)
        raise HTTPException(status_code=400, detail="Could not scan URL")


