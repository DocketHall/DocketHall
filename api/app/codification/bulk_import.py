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
import json
import os
import re
import socket
from urllib.parse import unquote, urljoin, urlparse
import uuid
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..agendas import _bucket, _storage
from ..auth import require_not_demo_mode, require_permission
from ..codification_parser import (
    clean_pdf_pages,
    count_subsections,
    extract_ordinance_metadata,
    extract_pdf_document,
    infer_section_info_from_filename,
    parse_code_pdf,
    split_section_body_into_children,
)
from ..db import pool
from ..tenancy import tenant_object_key
from .routes import _norm_node_type
from .schema import (
    MAX_CODE_PDF_BYTES,
    MAX_HTML_BYTES,
    MAX_ZIP_FILES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
    _ALLOWED_NODE_TYPES,
    _SAFE_FILENAME_RE,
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


def _upsert_section_tree(
    conn,
    chap_id: int,
    nodes: list[dict],
    parent_id: int | None,
    overwrite_existing: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]],
    ch_key: str,
    is_published: bool = True,
) -> None:
    next_sort = (
        conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM code_sections WHERE chapter_id = %s AND parent_id IS NOT DISTINCT FROM %s",
            (chap_id, parent_id),
        ).fetchone()
        or [0]
    )[0]

    for idx, sec in enumerate(nodes):
        sec_num = str(sec.get("section_number") or "").strip()
        if not sec_num:
            continue
        title = str(sec.get("title") or "").strip() or f"Section {sec_num}"
        ntype = _norm_node_type(sec.get("node_type") or ("series" if sec.get("children") else "section"))
        art = str(sec.get("article") or "").strip()
        body = str(sec.get("body") or "").strip()
        ord_ref = str(sec.get("ordinance_ref") or "").strip()
        eff_date = str(sec.get("effective_date") or "").strip()
        summary = str(sec.get("summary") or "").strip()
        src_url = str(sec.get("source_pdf_url") or "").strip()
        child_nodes = sec.get("children") if isinstance(sec.get("children"), list) else []

        existing_sec = conn.execute(
            "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
            "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
            (chap_id, sec_num),
        ).fetchone()

        if existing_sec and existing_sec[0] == parent_id:
            sec_num = f"{sec_num}-sub"
            existing_sec = conn.execute(
                "SELECT id, parent_id, node_type, title, article, body, ordinance_ref, effective_date, object_key, source_pdf_url "
                "FROM code_sections WHERE chapter_id = %s AND LOWER(section_number) = LOWER(%s)",
                (chap_id, sec_num),
            ).fetchone()

        if existing_sec and not overwrite_existing:
            stats["sections_skipped"] += 1
            sec_id = existing_sec[0]
        elif existing_sec:
            sec_id = existing_sec[0]
            next_title = existing_sec[3] if (existing_sec[3] and title.startswith("Section ")) else (title or existing_sec[3])
            next_art = art or existing_sec[4] or ""
            next_body = body if (child_nodes or body) else (existing_sec[5] or "")
            next_ord = ord_ref or existing_sec[6] or ""
            next_eff = eff_date or existing_sec[7] or ""
            next_src = src_url or existing_sec[9] or ""
            conn.execute(
                "UPDATE code_sections SET parent_id = %s, node_type = %s, title = %s, article = %s, body = %s, "
                "ordinance_ref = %s, effective_date = %s, source_pdf_url = %s, updated_at = now() WHERE id = %s",
                (parent_id, ntype, next_title, next_art, next_body, next_ord, next_eff, next_src, sec_id),
            )
            if next_body != (existing_sec[5] or "") or next_title != existing_sec[3]:
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sec_id, next_ord, next_eff, f"Imported PDF ({sec.get('source_filename', 'upload.pdf')})", existing_sec[5], next_body, user["username"]),
                )
            if parent_id is None:
                stats["sections_updated"] += 1
            else:
                stats["children_updated"] += 1
        else:
            next_sort += 1
            srow = conn.execute(
                "INSERT INTO code_sections (chapter_id, parent_id, node_type, section_number, article, title, summary, body, ordinance_ref, effective_date, source_pdf_url, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (chap_id, parent_id, ntype, sec_num, art, title, summary, body, ord_ref, eff_date, src_url, next_sort, is_published),
            ).fetchone()
            sec_id = srow[0]
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (sec_id, ord_ref, eff_date, f"Created from PDF ({sec.get('source_filename', 'upload.pdf')})", body, user["username"]),
            )
            if parent_id is None:
                stats["sections_created"] += 1
            else:
                stats["children_created"] += 1

        if parent_id is None:
            raw_pair = raw_by_key.get((ch_key, sec_num.lower()))
            if raw_pair:
                raw_name, raw_bytes = raw_pair
                obj_key = tenant_object_key(f"codification/{sec_id}/{uuid.uuid4().hex[:12]}_{raw_name}")
                try:
                    _storage().put_object(_bucket(), obj_key, io.BytesIO(raw_bytes), length=len(raw_bytes), content_type="application/pdf")
                    old_obj = existing_sec[8] if existing_sec else ""
                    conn.execute("UPDATE code_sections SET object_key = %s WHERE id = %s", (obj_key, sec_id))
                    if old_obj:
                        _remove_storage_objects([old_obj])
                except Exception as exc:
                    stats["warnings"].append(f"Section {sec_num}: stored text but PDF upload failed ({exc})")

        if child_nodes:
            _upsert_section_tree(
                conn, chap_id, child_nodes, sec_id, overwrite_existing, user, stats, raw_by_key, ch_key, is_published=is_published
            )


def _append_parsed_to_chapters(
    parsed: dict,
    source_label: str,
    merged_chapters: list[dict],
    chap_by_key: dict[str, dict],
    target_chap_info: dict | None,
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]] | None = None,
    raw_bytes: bytes | None = None,
    safe_fname: str = "",
    source_pdf_url: str = "",
    fallback_title: str = "",
) -> None:
    is_single = parsed.get("kind") == "section"
    for ch in parsed.get("chapters", []):
        ch_prefix = target_chap_info["code_prefix"] if target_chap_info else ch["code_prefix"]
        ch_title = target_chap_info["title"] if target_chap_info else ch["title"]
        ch_key = ch_prefix.lower()
        bucket_chap = chap_by_key.get(ch_key)
        if not bucket_chap:
            bucket_chap = {"code_prefix": ch_prefix, "title": ch_title, "sections": []}
            chap_by_key[ch_key] = bucket_chap
            merged_chapters.append(bucket_chap)
        for sec in ch.get("sections", []):
            sec_title = sec.get("title") or ""
            if fallback_title and (not sec_title or sec_title.startswith(("Section ", "Untitled"))):
                sec_title = fallback_title
            sec_copy = {**sec, "title": sec_title, "source_filename": source_label}
            if source_pdf_url:
                sec_copy["source_pdf_url"] = source_pdf_url
            bucket_chap["sections"].append(sec_copy)
            if is_single and raw_by_key is not None and raw_bytes is not None and safe_fname:
                raw_by_key[(ch_key, sec_copy["section_number"].lower())] = (safe_fname, raw_bytes)


def _commit_chapters_tree(
    conn,
    merged_chapters: list[dict],
    target_chap_info: dict | None,
    overwrite_existing: bool,
    publish_immediately: bool,
    user: dict,
    stats: dict,
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]],
) -> None:
    existing_chaps = {
        r[1].strip().lower(): (r[0], r[1], r[2])
        for r in conn.execute("SELECT id, code_prefix, title FROM code_chapters").fetchall()
    }
    next_chap_sort = (conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM code_chapters").fetchone() or [0])[0]

    for ch in merged_chapters:
        ch_key = str(ch.get("code_prefix") or "General").strip().lower()
        if target_chap_info is not None:
            chap_id = target_chap_info["id"]
            ch_key = target_chap_info["code_prefix"].strip().lower()
        elif ch_key in existing_chaps:
            chap_id = existing_chaps[ch_key][0]
        else:
            next_chap_sort += 1
            crow = conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (ch.get("code_prefix") or "General", ch.get("title") or "City Code", next_chap_sort, publish_immediately),
            ).fetchone()
            chap_id = crow[0]
            existing_chaps[ch_key] = (chap_id, ch.get("code_prefix"), ch.get("title"))
            stats["chapters_created"] += 1

        _upsert_section_tree(
            conn,
            chap_id,
            ch.get("sections") or [],
            None,
            overwrite_existing,
            user,
            stats,
            raw_by_key,
            ch_key,
            is_published=publish_immediately,
        )


@router.post("/sections/{section_id}/pdf")
async def upload_section_pdf(
    section_id: int,
    file: UploadFile = File(...),
    auto_extract: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    user: dict = Depends(require_permission("codification.manage")),
):
    raw = await file.read(MAX_CODE_PDF_BYTES + 1)
    if len(raw) > MAX_CODE_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds 50 MB limit")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file must be a valid PDF")

    orig_name = _SAFE_FILENAME_RE.sub("_", (file.filename or "section.pdf").strip()) or "section.pdf"
    obj_key = tenant_object_key(f"codification/{section_id}/{uuid.uuid4().hex[:12]}_{orig_name}")
    _storage().put_object(_bucket(), obj_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf")

    parsed_body = ""
    parsed_ord = ""
    parsed_eff = ""
    parsed_art = ""
    parsed_children: list[dict] = []
    used_ocr = False
    ocr_pages: list[int] = []
    pages = 0

    if auto_extract:
        try:
            parsed = await run_in_threadpool(parse_code_pdf, raw, orig_name, split_children, enable_ocr)
            pages = int(parsed.get("pages") or 0)
            used_ocr = bool(parsed.get("used_ocr"))
            ocr_pages = list(parsed.get("ocr_pages") or [])
            all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
            if len(all_secs) == 1:
                parsed_body = (all_secs[0].get("body") or "").strip()
                parsed_ord = all_secs[0].get("ordinance_ref") or ""
                parsed_eff = all_secs[0].get("effective_date") or ""
                parsed_art = all_secs[0].get("article") or ""
                parsed_children = list(all_secs[0].get("children") or [])
            else:
                doc_info = await run_in_threadpool(extract_pdf_document, raw, enable_ocr)
                pages = int(doc_info.get("page_count") or pages)
                used_ocr = bool(doc_info.get("used_ocr"))
                ocr_pages = list(doc_info.get("ocr_pages") or [])
                parsed_body = clean_pdf_pages(doc_info["pages_text"])
                meta = extract_ordinance_metadata(parsed_body, orig_name)
                parsed_ord = meta["ordinance_ref"]
                parsed_eff = meta["effective_date"]
        except Exception:
            parsed_body = ""

    children_created = 0
    with pool.connection() as conn:
        old = conn.execute(
            "SELECT chapter_id, object_key, body, ordinance_ref, effective_date, article, node_type FROM code_sections WHERE id = %s",
            (section_id,),
        ).fetchone()
        if not old:
            _remove_storage_objects([obj_key])
            raise HTTPException(status_code=404, detail="Section not found")
        chap_id = old[0]
        if parsed_body or parsed_children:
            next_ord = old[3] or parsed_ord
            next_eff = old[4] or parsed_eff
            next_art = old[5] or parsed_art
            next_ntype = "series" if parsed_children else (old[6] or "section")
            conn.execute(
                "UPDATE code_sections SET object_key = %s, node_type = %s, body = %s, ordinance_ref = %s, effective_date = %s, article = %s, updated_at = now() WHERE id = %s",
                (obj_key, next_ntype, parsed_body, next_ord, next_eff, next_art, section_id),
            )
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (section_id, next_ord, next_eff, f"Uploaded & auto-extracted PDF: {orig_name}", old[2], parsed_body, user["username"]),
            )
            if parsed_children:
                stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
                _upsert_section_tree(conn, chap_id, parsed_children, section_id, True, user, stats, {}, "")
                children_created = stats["children_created"]
        else:
            next_ord = old[3]
            next_eff = old[4]
            conn.execute("UPDATE code_sections SET object_key = %s, updated_at = now() WHERE id = %s", (obj_key, section_id))
            conn.execute(
                "INSERT INTO code_revisions (section_id, change_summary, edited_by) VALUES (%s, %s, %s)",
                (section_id, f"Uploaded PDF: {orig_name}", user["username"]),
            )
    if old[1]:
        _remove_storage_objects([old[1]])
    return {
        "ok": True,
        "has_uploaded_pdf": True,
        "extracted": bool(parsed_body or parsed_children),
        "pages": pages,
        "used_ocr": used_ocr,
        "ocr_pages": ocr_pages,
        "children_created": children_created,
        "body": parsed_body,
        "ordinance_ref": next_ord,
        "effective_date": next_eff,
    }


@router.get("/sections/{section_id}/revisions")
def list_section_revisions(section_id: int, _: dict = Depends(require_permission("codification.manage"))):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by, created_at "
            "FROM code_revisions WHERE section_id = %s ORDER BY id DESC",
            (section_id,),
        ).fetchall()
    return [
        {
            "id": r[0], "ordinance_number": r[1], "effective_date": r[2],
            "change_summary": r[3], "previous_body": r[4], "new_body": r[5],
            "edited_by": r[6], "created_at": r[7].isoformat() if r[7] else None,
        }
        for r in rows
    ]


@router.post("/sections/{section_id}/extract-pdf")
async def extract_section_pdf_text(
    section_id: int,
    raw: bool = False,
    enable_ocr: bool = True,
    _: dict = Depends(require_permission("codification.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT object_key, source_pdf_url FROM code_sections WHERE id = %s", (section_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
    obj_key, src_url = row[0], (row[1] or "").strip()

    def _run_extract() -> dict:
        pdf_bytes: bytes | None = None
        if obj_key:
            obj = _storage().get_object(_bucket(), obj_key)
            try:
                pdf_bytes = obj.read()
            finally:
                obj.close()
                obj.release_conn()
        elif src_url.startswith(("https://", "http://")):
            pdf_bytes = _fetch_public_pdf_bytes(src_url)
        else:
            raise ValueError("No uploaded PDF or source PDF URL on this section")

        doc_info = extract_pdf_document(pdf_bytes, enable_ocr=enable_ocr)
        pages_text = doc_info["pages_text"]
        if raw:
            combined = "\n\n".join(t for t in pages_text if t)
        else:
            combined = clean_pdf_pages(pages_text)
        meta = extract_ordinance_metadata(combined, src_url)
        return {
            "text": combined,
            "pages": doc_info["page_count"],
            "used_ocr": doc_info["used_ocr"],
            "ocr_pages": doc_info["ocr_pages"],
            "ordinance_ref": meta["ordinance_ref"],
            "effective_date": meta["effective_date"],
            "subsection_count": count_subsections(combined),
        }

    try:
        return await run_in_threadpool(_run_extract)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not extract PDF text: {exc}")


@router.post("/sections/{section_id}/reformat")
def reformat_section_body(
    section_id: int,
    apply: bool = False,
    user: dict = Depends(require_permission("codification.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT body, ordinance_ref, effective_date FROM code_sections WHERE id = %s",
            (section_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        cur_body, cur_ord, cur_eff = row[0] or "", row[1] or "", row[2] or ""
        cleaned = clean_pdf_pages([cur_body])
        meta = extract_ordinance_metadata(cleaned)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if apply and (cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff):
            conn.execute(
                "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                (cleaned, next_ord, next_eff, section_id),
            )
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, 'Reformatted code text', %s, %s, %s)",
                (section_id, next_ord, next_eff, cur_body, cleaned, user["username"]),
            )
    return {
        "id": section_id,
        "body": cleaned,
        "ordinance_ref": next_ord,
        "effective_date": next_eff,
        "subsection_count": count_subsections(cleaned),
        "applied": apply,
    }


@router.post("/sections/{section_id}/split")
def split_section_into_children_endpoint(
    section_id: int,
    apply: bool = False,
    user: dict = Depends(require_permission("codification.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT chapter_id, section_number, body, ordinance_ref, effective_date FROM code_sections WHERE id = %s",
            (section_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Section not found")
        chap_id, sec_num, cur_body, cur_ord, cur_eff = row[0], row[1], row[2] or "", row[3] or "", row[4] or ""
        cleaned = clean_pdf_pages([cur_body])
        preamble, children, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)

        created = 0
        updated = 0
        if apply and len(children) >= 2:
            meta = extract_ordinance_metadata(cleaned)
            next_ord = cur_ord or meta["ordinance_ref"]
            next_eff = cur_eff or meta["effective_date"]
            conn.execute(
                "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                (preamble, next_ord, next_eff, section_id),
            )
            conn.execute(
                "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (section_id, next_ord, next_eff, f"Split into {len(children)} child sections ({scheme})", cur_body, preamble, user["username"]),
            )
            stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}
            _upsert_section_tree(conn, chap_id, children, section_id, True, user, stats, {}, "")
            created = stats["children_created"]
            updated = stats["children_updated"]

    return {
        "id": section_id,
        "scheme": scheme,
        "preamble": preamble,
        "children_count": len(children),
        "children": [
            {"section_number": c["section_number"], "title": c["title"], "body_length": len(c.get("body") or "")}
            for c in children
        ],
        "children_created": created,
        "children_updated": updated,
        "applied": bool(apply and len(children) >= 2),
    }


def _preview_nodes(nodes: list[dict]) -> tuple[list[dict], int]:
    out = []
    count = 0
    for s in nodes:
        kids, k_cnt = _preview_nodes(s.get("children") or [])
        count += 1 + k_cnt
        item = {
            "section_number": s.get("section_number", ""),
            "node_type": s.get("node_type", "section"),
            "article": s.get("article", ""),
            "title": s.get("title", ""),
            "summary": s.get("summary", ""),
            "body": s.get("body", ""),
            "ordinance_ref": s.get("ordinance_ref", ""),
            "effective_date": s.get("effective_date", ""),
            "subsection_count": s.get("subsection_count", 0),
            "body_length": len(s.get("body") or ""),
            "body_preview": (s.get("body") or "")[:360],
            "source_filename": s.get("source_filename", ""),
            "children": kids,
        }
        if s.get("source_pdf_url"):
            item["source_pdf_url"] = s["source_pdf_url"]
        out.append(item)
    return (out, count)


def _build_preview_payload(
    merged_chapters: list[dict],
    files_processed: int,
    ocr_files: int,
    ocr_pages_total: int,
    warnings: list[str],
    failed: list[dict] | None = None,
) -> dict:
    preview_chapters = []
    total_nodes = 0
    for ch in merged_chapters:
        p_secs, n_cnt = _preview_nodes(ch.get("sections") or [])
        total_nodes += n_cnt
        preview_chapters.append({
            "code_prefix": ch["code_prefix"],
            "title": ch["title"],
            "sections": p_secs,
        })
    payload = {
        "mode": "preview",
        "files_processed": files_processed,
        "total_sections": len([s for ch in preview_chapters for s in ch["sections"]]),
        "total_nodes": total_nodes,
        "ocr_files": ocr_files,
        "ocr_pages": ocr_pages_total,
        "chapters": preview_chapters,
        "warnings": warnings,
    }
    if failed is not None:
        payload["failed"] = failed
    return payload


def _resolve_target_chapter(target_chapter_id: int | None) -> dict | None:
    if target_chapter_id is None:
        return None
    with pool.connection() as conn:
        crow = conn.execute(
            "SELECT id, code_prefix, title FROM code_chapters WHERE id = %s",
            (target_chapter_id,),
        ).fetchone()
    if not crow:
        raise HTTPException(status_code=404, detail="Target chapter not found")
    return {"id": crow[0], "code_prefix": crow[1], "title": crow[2]}


@router.post("/import-pdfs")
async def import_code_pdfs(
    files: list[UploadFile] = File(...),
    commit: bool = Form(False),
    target_chapter_id: int | None = Form(None),
    overwrite_existing: bool = Form(True),
    split_children: bool = Form(True),
    enable_ocr: bool = Form(True),
    publish_immediately: bool = Form(True),
    override_tree_json: str | None = Form(None),
    user: dict = Depends(require_permission("codification.manage")),
):
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one PDF or .zip file")

    merged_chapters: list[dict] = []
    chap_by_key: dict[str, dict] = {}
    warnings: list[str] = []
    files_processed = 0
    ocr_files = 0
    ocr_pages_total = 0
    raw_by_key: dict[tuple[str, str], tuple[str, bytes]] = {}
    target_chap_info = _resolve_target_chapter(target_chapter_id)

    pdf_entries: list[tuple[str, str, bytes]] = []
    for up in files:
        orig_label = (up.filename or "upload.pdf").strip() or "upload.pdf"
        safe_fname = _SAFE_FILENAME_RE.sub("_", orig_label) or "upload.pdf"
        raw = await up.read(MAX_ZIP_UNCOMPRESSED_BYTES + 1 if orig_label.lower().endswith(".zip") else MAX_CODE_PDF_BYTES + 1)
        if orig_label.lower().endswith(".zip") or raw[:4] == b"PK\x03\x04":
            for inner_name, inner_bytes in _unpack_pdf_zip(raw, orig_label, warnings):
                safe_inner = _SAFE_FILENAME_RE.sub("_", inner_name) or "section.pdf"
                pdf_entries.append((inner_name, safe_inner, inner_bytes))
            continue
        if len(raw) > MAX_CODE_PDF_BYTES:
            warnings.append(f"{orig_label}: skipped (exceeds 50 MB limit)")
            continue
        if not raw.startswith(b"%PDF-"):
            warnings.append(f"{orig_label}: skipped (not a valid PDF)")
            continue
        pdf_entries.append((orig_label, safe_fname, raw))

    for orig_label, safe_fname, raw in pdf_entries:
        parsed = await run_in_threadpool(parse_code_pdf, raw, orig_label, split_children, enable_ocr)
        files_processed += 1
        if parsed.get("used_ocr"):
            ocr_files += 1
            ocr_pages_total += len(parsed.get("ocr_pages") or [])
        warnings.extend(parsed.get("warnings") or [])
        _append_parsed_to_chapters(
            parsed,
            orig_label,
            merged_chapters,
            chap_by_key,
            target_chap_info,
            raw_by_key=raw_by_key,
            raw_bytes=raw,
            safe_fname=safe_fname,
        )

    if commit and override_tree_json:
        try:
            custom_chapters = json.loads(override_tree_json)
            if not isinstance(custom_chapters, list):
                raise ValueError("override_tree_json must be a JSON array")
            merged_chapters = [ch for ch in custom_chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid override_tree_json: {exc}")

    if not commit:
        return _build_preview_payload(merged_chapters, files_processed, ocr_files, ocr_pages_total, warnings)

    stats = {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": warnings,
    }
    with pool.connection() as conn:
        _commit_chapters_tree(
            conn, merged_chapters, target_chap_info, overwrite_existing, publish_immediately, user, stats, raw_by_key
        )

    return {
        "mode": "committed",
        "files_processed": files_processed,
        "ocr_files": ocr_files,
        "ocr_pages": ocr_pages_total,
        **stats,
    }


class ImportTreeIn(BaseModel):
    chapters: list[dict]
    target_chapter_id: int | None = None
    overwrite_existing: bool = True
    publish_immediately: bool = True


@router.post("/import-tree")
def import_code_tree(
    body: ImportTreeIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    if not body.chapters:
        raise HTTPException(status_code=400, detail="No chapters supplied for import")
    target_chap_info = _resolve_target_chapter(body.target_chapter_id)
    cleaned_chaps = [ch for ch in body.chapters if isinstance(ch, dict) and isinstance(ch.get("sections"), list)]
    stats = {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": [],
    }
    with pool.connection() as conn:
        _commit_chapters_tree(
            conn, cleaned_chaps, target_chap_info, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
    return {"mode": "committed", **stats}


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
    from .auth import require_not_demo_mode
    require_not_demo_mode("External URL discovery")
    if not (body.page_url or "").strip() and not (body.urls_text or "").strip():
        raise HTTPException(status_code=400, detail="Enter a webpage URL or paste PDF URLs")
    try:
        return await run_in_threadpool(_discover_urls_worker, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not scan URL: {exc}")


class ImportUrlItem(BaseModel):
    url: str
    title: str = ""
    link_text: str = ""


class ImportUrlsIn(BaseModel):
    items: list[ImportUrlItem]
    commit: bool = False
    target_chapter_id: int | None = None
    overwrite_existing: bool = True
    split_children: bool = True
    enable_ocr: bool = True
    publish_immediately: bool = True


def _import_urls_worker(body: ImportUrlsIn, user: dict) -> dict:
    target_chap_info = _resolve_target_chapter(body.target_chapter_id)
    merged_chapters: list[dict] = []
    chap_by_key: dict[str, dict] = {}
    warnings: list[str] = []
    failed: list[dict] = []
    files_processed = 0
    ocr_files = 0
    ocr_pages_total = 0

    for item in body.items:
        url = (item.url or "").strip()
        if not url:
            continue
        parsed_u = urlparse(url)
        fname = unquote(os.path.basename(parsed_u.path)) or "document.pdf"
        try:
            raw = _fetch_public_pdf_bytes(url)
            parsed = parse_code_pdf(raw, fname, split_children=body.split_children, enable_ocr=body.enable_ocr)
            files_processed += 1
            if parsed.get("used_ocr"):
                ocr_files += 1
                ocr_pages_total += len(parsed.get("ocr_pages") or [])
            warnings.extend(parsed.get("warnings") or [])
            fallback_title = (item.title or item.link_text or "").strip()
            _append_parsed_to_chapters(
                parsed,
                fname,
                merged_chapters,
                chap_by_key,
                target_chap_info,
                source_pdf_url=url,
                fallback_title=fallback_title,
            )
        except Exception as exc:
            failed.append({"url": url, "filename": fname, "error": str(exc)})

    if not body.commit:
        return _build_preview_payload(merged_chapters, files_processed, ocr_files, ocr_pages_total, warnings, failed=failed)

    stats = {
        "chapters_created": 0,
        "sections_created": 0,
        "sections_updated": 0,
        "sections_skipped": 0,
        "children_created": 0,
        "children_updated": 0,
        "warnings": warnings,
    }
    with pool.connection() as conn:
        _commit_chapters_tree(
            conn, merged_chapters, target_chap_info, body.overwrite_existing, body.publish_immediately, user, stats, {}
        )
    return {
        "mode": "committed",
        "files_processed": files_processed,
        "ocr_files": ocr_files,
        "ocr_pages": ocr_pages_total,
        "failed": failed,
        **stats,
    }


@router.post("/import-urls")
async def import_code_urls(
    body: ImportUrlsIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    require_not_demo_mode("External URL import")
    if not body.items:
        raise HTTPException(status_code=400, detail="Select at least one PDF URL")
    return await run_in_threadpool(_import_urls_worker, body, user)


def _reextract_single_section(
    row_tuple: tuple,
    split_children: bool,
    enable_ocr: bool,
    user: dict,
    tree_stats: dict,
) -> tuple[bool, bool]:
    """Download/read linked or uploaded PDF for a single section row and update tree. Returns (updated, used_ocr)."""
    sec_id, chap_id, sec_num, cur_art, cur_body, cur_ord, cur_eff, src_url, obj_key = row_tuple[:9]
    src = (src_url or "").strip()
    if obj_key:
        obj = _storage().get_object(_bucket(), obj_key)
        try:
            raw_bytes = obj.read()
        finally:
            obj.close()
            obj.release_conn()
        fname = obj_key.rsplit("/", 1)[-1]
    elif src.startswith(("http://", "https://")):
        raw_bytes = _fetch_public_pdf_bytes(src)
        fname = src.rsplit("/", 1)[-1]
    else:
        return (False, False)

    parsed = parse_code_pdf(raw_bytes, fname, split_children=split_children, enable_ocr=enable_ocr)
    used_ocr = bool(parsed.get("used_ocr"))
    all_secs = [s for ch in parsed.get("chapters", []) for s in ch.get("sections", [])]
    if not all_secs:
        return (False, used_ocr)

    if len(all_secs) == 1:
        sec_data = all_secs[0]
        next_body = (sec_data.get("body") or "").strip()
        next_kids = list(sec_data.get("children") or [])
        if not next_body and not next_kids:
            return (False, used_ocr)
        next_art = cur_art or sec_data.get("article") or ""
        next_ord = cur_ord or sec_data.get("ordinance_ref") or ""
        next_eff = cur_eff or sec_data.get("effective_date") or ""
        next_ntype = "series" if next_kids else "section"
    else:
        next_body = ""
        next_kids = all_secs
        next_art = cur_art or ""
        next_ord = cur_ord or ""
        next_eff = cur_eff or ""
        next_ntype = "series"

    with pool.connection() as conn:
        conn.execute(
            "UPDATE code_sections SET node_type = %s, article = %s, body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
            (next_ntype, next_art, next_body, next_ord, next_eff, sec_id),
        )
        conn.execute(
            "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                sec_id,
                next_ord,
                next_eff,
                f"Auto-imported from linked PDF ({'OCR, ' if used_ocr else ''}{len(next_kids)} child sections)",
                cur_body or "",
                next_body,
                user["username"],
            ),
        )
        if next_kids:
            _upsert_section_tree(conn, chap_id, next_kids, sec_id, True, user, tree_stats, {}, "")
    return (True, used_ocr)


def _split_or_reformat_row(
    sec_id: int,
    chap_id: int,
    sec_num: str,
    cur_body: str,
    cur_ord: str,
    cur_eff: str,
    src_url: str,
    has_children: bool,
    allow_split: bool,
    allow_reformat: bool,
    user: dict,
    tree_stats: dict,
) -> str:
    """Split monolith body into children and/or clean existing text. Returns 'split' | 'reformatted' | 'skipped'."""
    if not (cur_body or "").strip():
        return "skipped"
    cleaned = clean_pdf_pages([cur_body])
    if allow_split and not has_children:
        preamble, split_kids, scheme = split_section_body_into_children(cleaned, parent_number=sec_num)
        if len(split_kids) >= 2:
            meta = extract_ordinance_metadata(cleaned, src_url)
            next_ord = cur_ord or meta["ordinance_ref"]
            next_eff = cur_eff or meta["effective_date"]
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET node_type = 'series', body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (preamble, next_ord, next_eff, sec_id),
                )
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sec_id, next_ord, next_eff, f"Split monolith into {len(split_kids)} child sections ({scheme})", cur_body, preamble, user["username"]),
                )
                _upsert_section_tree(conn, chap_id, split_kids, sec_id, True, user, tree_stats, {}, "")
            return "split"
    if allow_reformat:
        meta = extract_ordinance_metadata(cleaned, src_url)
        next_ord = cur_ord or meta["ordinance_ref"]
        next_eff = cur_eff or meta["effective_date"]
        if cleaned != cur_body or next_ord != cur_ord or next_eff != cur_eff:
            with pool.connection() as conn:
                conn.execute(
                    "UPDATE code_sections SET body = %s, ordinance_ref = %s, effective_date = %s, updated_at = now() WHERE id = %s",
                    (cleaned, next_ord, next_eff, sec_id),
                )
                conn.execute(
                    "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                    "VALUES (%s, %s, %s, 'Batch reformatted code text', %s, %s, %s)",
                    (sec_id, next_ord, next_eff, cur_body, cleaned, user["username"]),
                )
            return "reformatted"
    return "skipped"


class BulkImportLinkedIn(BaseModel):
    chapter_id: int | None = None
    only_empty: bool = True
    reformat_existing: bool = True
    split_children: bool = True
    enable_ocr: bool = True
    split_existing_monoliths: bool = True


def _run_bulk_linked_worker(body: BulkImportLinkedIn, user: dict) -> dict:
    where = "WHERE parent_id IS NULL" + (" AND chapter_id = %s" if body.chapter_id is not None else "")
    params = (body.chapter_id,) if body.chapter_id is not None else ()
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
            f"       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count "
            f"FROM code_sections {where} ORDER BY sort_order ASC, id ASC",
            params,
        ).fetchall()

    imported = 0
    reformatted = 0
    ocr_used_count = 0
    skipped = 0
    failed: list[dict] = []
    tree_stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}

    for row in rows:
        sec_id, chap_id, sec_num, cur_art, cur_body, cur_ord, cur_eff, src_url, obj_key, child_count = row
        has_body = bool((cur_body or "").strip())
        has_children = int(child_count or 0) > 0
        src = (src_url or "").strip()

        if (obj_key or src.startswith(("http://", "https://"))) and (not body.only_empty or (not has_body and not has_children)):
            try:
                did_imp, used_ocr = _reextract_single_section(row, body.split_children, body.enable_ocr, user, tree_stats)
                if used_ocr:
                    ocr_used_count += 1
                if did_imp:
                    imported += 1
                else:
                    skipped += 1
            except Exception as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc)})
        else:
            outcome = _split_or_reformat_row(
                sec_id,
                chap_id,
                sec_num,
                cur_body or "",
                cur_ord or "",
                cur_eff or "",
                src,
                has_children,
                allow_split=(body.split_children and body.split_existing_monoliths),
                allow_reformat=body.reformat_existing,
                user=user,
                tree_stats=tree_stats,
            )
            if outcome in ("split", "reformatted"):
                reformatted += 1
            else:
                skipped += 1

    return {
        "imported": imported,
        "children_created": tree_stats["children_created"],
        "children_updated": tree_stats["children_updated"],
        "ocr_used_count": ocr_used_count,
        "reformatted": reformatted,
        "skipped": skipped,
        "failed": failed,
    }


@router.post("/import-linked-pdfs")
async def bulk_import_linked_pdfs(
    body: BulkImportLinkedIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    return await run_in_threadpool(_run_bulk_linked_worker, body, user)


class BulkSectionActionIn(BaseModel):
    section_ids: list[int]
    action: str
    include_descendants: bool = True
    target_chapter_id: int | None = None
    enable_ocr: bool = True
    split_children: bool = True


_ALLOWED_BULK_ACTIONS = {"publish", "unpublish", "reformat", "split", "reextract", "move_chapter", "delete"}


def _bulk_section_action_worker(body: BulkSectionActionIn, user: dict) -> dict:
    action = (body.action or "").strip().lower()
    raw_ids = sorted({int(x) for x in body.section_ids if int(x) > 0})
    if not raw_ids:
        return {"action": action, "affected": 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

    with pool.connection() as conn:
        if body.include_descendants:
            target_ids = [
                r[0]
                for r in conn.execute(
                    "WITH RECURSIVE sub AS ("
                    "  SELECT id FROM code_sections WHERE id = ANY(%s) "
                    "  UNION "
                    "  SELECT cs.id FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                    ") SELECT id FROM sub",
                    (raw_ids,),
                ).fetchall()
            ]
        else:
            target_ids = raw_ids

        if not target_ids:
            return {"action": action, "affected": 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

        if action in ("publish", "unpublish"):
            pub_val = action == "publish"
            res = conn.execute(
                "UPDATE code_sections SET is_published = %s, updated_at = now() WHERE id = ANY(%s)",
                (pub_val, target_ids),
            )
            return {"action": action, "affected": res.rowcount or 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

        if action == "delete":
            obj_keys = [
                r[0]
                for r in conn.execute(
                    "WITH RECURSIVE sub AS ("
                    "  SELECT id, object_key FROM code_sections WHERE id = ANY(%s) "
                    "  UNION "
                    "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                    ") SELECT object_key FROM sub WHERE object_key <> ''",
                    (raw_ids,),
                ).fetchall()
            ]
            # Deleting selected top/chosen IDs cascades to their descendants
            res = conn.execute("DELETE FROM code_sections WHERE id = ANY(%s)", (raw_ids,))
            if obj_keys:
                _remove_storage_objects(obj_keys)
            return {"action": action, "affected": res.rowcount or 0, "skipped": 0, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": []}

        if action == "move_chapter":
            if body.target_chapter_id is None:
                raise ValueError("target_chapter_id is required for move_chapter")
            crow = conn.execute("SELECT id FROM code_chapters WHERE id = %s", (body.target_chapter_id,)).fetchone()
            if not crow:
                raise ValueError("Target chapter not found")
            sel_set = set(raw_ids)
            sel_rows = conn.execute(
                "SELECT id, chapter_id, parent_id, section_number FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
                (raw_ids,),
            ).fetchall()
            # Process roots of the selected subset (nodes whose parent isn't also selected)
            roots = [(sid, cid, pid, snum) for sid, cid, pid, snum in sel_rows if pid not in sel_set]
            affected = 0
            skipped = 0
            failed: list[dict] = []
            for sid, old_cid, old_pid, snum in roots:
                if old_cid == body.target_chapter_id:
                    skipped += 1
                    continue
                subtree_ids = [
                    r[0]
                    for r in conn.execute(
                        "WITH RECURSIVE sub AS ("
                        "  SELECT id FROM code_sections WHERE id = %s "
                        "  UNION "
                        "  SELECT cs.id FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
                        ") SELECT id FROM sub",
                        (sid,),
                    ).fetchall()
                ]
                try:
                    with conn.transaction():
                        if old_pid is not None:
                            conn.execute("UPDATE code_sections SET parent_id = NULL WHERE id = %s", (sid,))
                        res = conn.execute(
                            "UPDATE code_sections SET chapter_id = %s, updated_at = now() WHERE id = ANY(%s)",
                            (body.target_chapter_id, subtree_ids),
                        )
                        affected += res.rowcount or 0
                except Exception as exc:
                    failed.append({"id": sid, "section_number": snum, "error": f"Conflict moving {snum}: {exc}"})
            return {"action": action, "affected": affected, "skipped": skipped, "children_created": 0, "children_updated": 0, "ocr_used_count": 0, "failed": failed}

        rows = conn.execute(
            "SELECT id, chapter_id, section_number, article, body, ordinance_ref, effective_date, source_pdf_url, object_key, "
            "       (SELECT COUNT(*) FROM code_sections c WHERE c.parent_id = code_sections.id) AS child_count "
            "FROM code_sections WHERE id = ANY(%s) ORDER BY sort_order ASC, id ASC",
            (target_ids,),
        ).fetchall()

    affected = 0
    skipped = 0
    ocr_used_count = 0
    failed = []
    tree_stats = {"sections_created": 0, "sections_updated": 0, "sections_skipped": 0, "children_created": 0, "children_updated": 0, "warnings": []}

    for row in rows:
        sec_id, chap_id, sec_num, cur_art, cur_body, cur_ord, cur_eff, src_url, obj_key, child_count = row
        has_children = int(child_count or 0) > 0
        src = (src_url or "").strip()
        if action == "reextract":
            if not (obj_key or src.startswith(("http://", "https://"))):
                skipped += 1
                continue
            try:
                did_imp, used_ocr = _reextract_single_section(row, body.split_children, body.enable_ocr, user, tree_stats)
                if used_ocr:
                    ocr_used_count += 1
                if did_imp:
                    affected += 1
                else:
                    skipped += 1
            except Exception as exc:
                failed.append({"id": sec_id, "section_number": sec_num, "error": str(exc)})
        else:
            outcome = _split_or_reformat_row(
                sec_id,
                chap_id,
                sec_num,
                cur_body or "",
                cur_ord or "",
                cur_eff or "",
                src,
                has_children,
                allow_split=(action == "split"),
                allow_reformat=(action == "reformat"),
                user=user,
                tree_stats=tree_stats,
            )
            if outcome == action or (action == "split" and outcome == "split") or (action == "reformat" and outcome == "reformatted"):
                affected += 1
            else:
                skipped += 1

    return {
        "action": action,
        "affected": affected,
        "skipped": skipped,
        "children_created": tree_stats["children_created"],
        "children_updated": tree_stats["children_updated"],
        "ocr_used_count": ocr_used_count,
        "failed": failed,
    }


@router.post("/sections/bulk-action")
async def bulk_section_action(
    body: BulkSectionActionIn,
    user: dict = Depends(require_permission("codification.manage")),
):
    action = (body.action or "").strip().lower()
    if action not in _ALLOWED_BULK_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported bulk action: {body.action}")
    try:
        return await run_in_threadpool(_bulk_section_action_worker, body, user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
