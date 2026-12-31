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
import os
import re
import time
from urllib.parse import unquote, urljoin, urlparse
import zipfile
import zlib

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ...auth.sessions import require_permission
from ...storage import CODE_PDF
from .parser import (
    infer_section_info_from_filename,
)
from .schema import (
    MAX_HTML_BYTES,
    MAX_ZIP_FILES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
)
from ...auth import config as auth_config
from ...other_sites import external_search, http_client
from ...text.untrusted_text import storable_text
from ...text.words import counted
import logging
import urllib.request
from .staff_answers import DiscoveredPdfsOut

router = APIRouter()


def is_safe_public_http_url(url: str) -> bool:
    raw = (url or "").strip()
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return False
    try:
        _, pinned = external_search.resolve_public_url(raw, resolve_dns=True)
        return bool(pinned)
    except ValueError:
        return False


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
    clean_url = (url or "").strip()
    parsed = urlparse(clean_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must resolve to a public HTTP/HTTPS address")
    req = urllib.request.Request(clean_url, headers={"User-Agent": "DocketHall-Codification/1.0"})
    with http_client.public_urlopen(http_client.CODE_SOURCE, req, timeout=timeout, max_redirects=3) as resp:
        final_url = resp.geturl() or clean_url
        if not is_safe_public_http_url(final_url):
            raise ValueError("Final URL must resolve to a public HTTP/HTTPS address")
        raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("Downloaded resource exceeds size limit")
    return (final_url, raw)


def fetch_public_pdf_bytes(url: str) -> bytes:
    _, raw = _open_public_url(url, CODE_PDF.max_bytes, timeout=25)
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Downloaded resource is not a valid PDF")
    return raw


def _fetch_public_html(url: str) -> tuple[str, str]:
    final_url, raw = _open_public_url(url, MAX_HTML_BYTES, timeout=15)
    return (final_url, storable_text(raw.decode("utf-8", errors="replace")))


_MAX_NAMES_LISTED = 200


def _entry_name(info: zipfile.ZipInfo) -> str | None:
    """The file's own name, or None for a folder, a hidden file or what macOS adds."""
    if info.is_dir():
        return None
    parts = [p for p in info.filename.replace("\\", "/").split("/") if p]
    if not parts or any(p == "__MACOSX" or p.startswith(".") for p in parts):
        return None
    return parts[-1]


def _read_zip_pdf(zf: zipfile.ZipFile, info: zipfile.ZipInfo, label: str, total_bytes: int, warnings: list[str]) -> bytes | None:
    """One PDF from the archive, or None with a warning when it cannot be used."""
    if info.file_size > CODE_PDF.max_bytes or total_bytes + info.file_size > MAX_ZIP_UNCOMPRESSED_BYTES:
        warnings.append(f"{label}: skipped (exceeds zip extraction size limit)")
        return None
    try:
        with zf.open(info, "r") as fh:
            data = fh.read(info.file_size)  # checked above
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError):
        warnings.append(f"{label}: skipped (damaged, encrypted, or unsupported entry)")
        return None
    if not data.startswith(b"%PDF-"):
        warnings.append(f"{label}: skipped (not a valid PDF)")
        return None
    return data


def unpack_pdf_zip(raw: bytes, zip_name: str, warnings: list[str]) -> list[tuple[str, bytes]]:
    """Safely extract valid PDF entries from an uploaded .zip archive."""
    out: list[tuple[str, bytes]] = []
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        warnings.append(f"{zip_name}: skipped (not a valid .zip archive)")
        return out

    total_bytes = 0
    not_pdfs: list[str] = []
    with zf:
        for info in sorted(zf.infolist(), key=lambda i: i.filename.lower()):
            base = _entry_name(info)
            if base is None:
                continue
            if not base.lower().endswith(".pdf"):
                not_pdfs.append(base)
                continue
            if len(out) >= MAX_ZIP_FILES:
                warnings.append(f"{zip_name}: capped at {MAX_ZIP_FILES} PDFs per archive")
                break
            data = _read_zip_pdf(zf, info, f"{zip_name}/{base}", total_bytes, warnings)
            if data is None:
                continue
            total_bytes += len(data)
            out.append((base, data))
    if not_pdfs:
        names = ", ".join(not_pdfs[:_MAX_NAMES_LISTED])
        more = f" and {len(not_pdfs) - _MAX_NAMES_LISTED} more" if len(not_pdfs) > _MAX_NAMES_LISTED else ""
        warnings.append(f"{zip_name}: {counted(len(not_pdfs), 'file')} skipped (only PDF files can be imported): {names}{more}")
    return out


_MAX_DISCOVER_URL_LINES = 200
_MAX_DISCOVERED_ITEMS = 500
# /import-urls accepts nothing longer than these
_MAX_ITEM_URL_CHARS = 2048
_MAX_ITEM_TEXT_CHARS = 300
# Looking up an address takes seconds when its name server does not answer
_MAX_LOOKUP_SECONDS = 30


class DiscoverUrlsIn(BaseModel):
    page_url: str = Field("", max_length=2048)
    urls_text: str = Field("", max_length=65536)


def _within_limits(items: list[dict], warnings: list[str]) -> list[dict]:
    usable = [it for it in items if len(it["url"]) <= _MAX_ITEM_URL_CHARS]
    if len(usable) < len(items):
        warnings.append(f"Skipped {counted(len(items) - len(usable), 'link')} with an address over {_MAX_ITEM_URL_CHARS} characters")
    if len(usable) > _MAX_DISCOVERED_ITEMS:
        warnings.append(f"Showing the first {_MAX_DISCOVERED_ITEMS} of {len(usable)} PDF links")
    return usable[:_MAX_DISCOVERED_ITEMS]


def _public_links(items: list[dict], found_on_page: set[str], warnings: list[str]) -> list[dict]:
    """The links to public addresses. Each site is looked up once, for ``_MAX_LOOKUP_SECONDS`` in all."""
    give_up_at = time.monotonic() + _MAX_LOOKUP_SECONDS
    sites: dict[tuple[str, str], bool] = {}
    public: list[dict] = []
    unchecked = 0
    for it in items:
        parsed = urlparse(it["url"])
        site = (parsed.scheme, parsed.netloc)
        if site not in sites:
            if time.monotonic() >= give_up_at:
                unchecked += 1
                continue
            sites[site] = is_safe_public_http_url(it["url"])
        if sites[site]:
            public.append(it)
        else:
            kind = "discovered" if it["url"] in found_on_page else "or invalid"
            warnings.append(f"Skipped disallowed {kind} URL: {it['url']}")
    if unchecked:
        warnings.append(f"Skipped {counted(unchecked, 'link')} because looking up their websites took too long. Try fewer at a time.")
    return public


def _discover_urls_worker(body: DiscoverUrlsIn) -> dict:
    page_title = ""
    items: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    page_u = (body.page_url or "").strip()
    if page_u:
        if not is_safe_public_http_url(page_u):
            raise ValueError("Webpage URL must resolve to a public HTTP/HTTPS address")
        final_url, html = _fetch_public_html(page_u)
        page_title, discovered = extract_pdf_links_from_html(html, final_url)
        items.extend(discovered)
        seen.update(it["url"] for it in discovered)
    found_on_page = set(seen)

    url_lines = [ln.strip() for ln in (body.urls_text or "").splitlines() if ln.strip()]
    if len(url_lines) > _MAX_DISCOVER_URL_LINES:
        warnings.append(f"Truncated pasted URL list to {_MAX_DISCOVER_URL_LINES} URLs")
        url_lines = url_lines[:_MAX_DISCOVER_URL_LINES]

    for u in url_lines:
        if u in seen:
            continue
        seen.add(u)
        try:
            parsed = urlparse(u)
        except ValueError:
            warnings.append(f"Skipped disallowed or invalid URL: {u}")
            continue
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

    usable = _public_links(_within_limits(items, warnings), found_on_page, warnings)
    for it in usable:
        it["title"] = it["title"][:_MAX_ITEM_TEXT_CHARS]
        it["link_text"] = it["link_text"][:_MAX_ITEM_TEXT_CHARS]
    return {"page_title": page_title[:_MAX_ITEM_TEXT_CHARS], "items": usable, "warnings": warnings}


@router.post("/discover-urls", response_model=DiscoveredPdfsOut, response_model_exclude_unset=True)
async def discover_code_pdf_urls(
    body: DiscoverUrlsIn,
    _: dict = Depends(require_permission("codification.manage")),
):
    # audit-exempt: read-only URL discovery endpoint
    auth_config.require_not_demo_mode("External URL discovery")
    if not (body.page_url or "").strip() and not (body.urls_text or "").strip():
        raise HTTPException(status_code=400, detail="Enter a webpage URL or paste PDF URLs")
    try:
        return await run_in_threadpool(_discover_urls_worker, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).warning("URL discovery scan failed", exc_info=True)
        raise HTTPException(status_code=400, detail="Could not scan URL") from exc
