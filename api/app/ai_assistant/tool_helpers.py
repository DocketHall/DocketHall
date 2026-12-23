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

"""AI Assistant model config, provider helpers, and Gemini tool declarations."""
from __future__ import annotations


from defusedxml import ElementTree as ET
from fastapi import HTTPException, Request
from pydantic import BaseModel, ValidationError
from psycopg import sql

from ..rate_limit import get_client_ip, rate_limiter
from ..slugs import slugify


from .. import tenancy
from ..rows import Conn, Row
import io
import zipfile

_PUBLIC_AI_LIMITER = rate_limiter
_PUBLIC_RATE_LOCK = rate_limiter._lock
_PUBLIC_RATE_HITS = rate_limiter._hits


def check_public_ai_rate_limit(request: Request, limit: int = 20, window_sec: int = 300) -> None:
    ip = get_client_ip(request)
    slug = tenancy.get_current_tenant_slug() or "default"
    allowed, _, retry_after = rate_limiter.check(f"{slug}:ai_public", ip, limit, window_sec)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def require_screen_limits(model: type[BaseModel], **values) -> None:
    """Refuse values the screen's request model would refuse, such as text that is too long."""
    try:
        model(**values)
    except ValidationError as exc:
        error = exc.errors()[0]
        field = ".".join(str(part) for part in error["loc"])
        raise HTTPException(status_code=400, detail=f"{field}: {error['msg']}") from None


def require_text(value: str, detail: str) -> None:
    """The screens' refusal of a blank title, name or question."""
    if not value:
        raise HTTPException(status_code=400, detail=detail)


def find_active_facility(conn: Conn, name: str) -> Row | None:
    """Look up an active reservable facility by its exact name; a near match could book the wrong place."""
    return conn.execute(
        "SELECT id, name, daily_fee, hourly_fee, deposit_amount FROM reservable_facilities "
        "WHERE is_active = TRUE AND LOWER(trim(name)) = LOWER(trim(%s)) ORDER BY id LIMIT 1",
        (name,),
    ).fetchone()


def find_cms_record(conn: Conn, table: str, rec_id, title_match: str, *, has_slug: bool = True) -> Row | None:
    """Find a CMS row (blog_posts, city_notices, city_pages) by ID, or by its exact title or slug.

    An ID that does not exist finds nothing, and a title shared by several records is refused:
    the assistant must never change a record other than the one that was named.
    """
    tbl = sql.Identifier(table)
    if rec_id is not None:
        try:
            rid = int(rec_id)
        except (TypeError, ValueError):
            return None
        return conn.execute(sql.SQL("SELECT id, title FROM {} WHERE id = %s").format(tbl), (rid,)).fetchone()
    match = (title_match or "").strip()
    if not match:
        return None
    rows = conn.execute(
        sql.SQL("SELECT id, title FROM {} WHERE LOWER(trim(title)) = LOWER(%s) ORDER BY id DESC LIMIT 5").format(tbl),
        (match,),
    ).fetchall()
    if len(rows) > 1:
        ids = ", ".join(str(r["id"]) for r in rows)
        raise HTTPException(status_code=409, detail=f"Several records are titled '{match}' (IDs {ids}). Use the ID.")
    if rows:
        return rows[0]
    if not has_slug:
        return None
    # As typed first: addresses saved under earlier rules may keep accents.
    for guess in (match.lower(), slugify(match)):
        if guess:
            row = conn.execute(sql.SQL("SELECT id, title FROM {} WHERE slug = %s").format(tbl), (guess,)).fetchone()
            if row:
                return row
    return None


def format_blog_body(body_txt: str) -> str:
    txt = body_txt.strip()
    if not txt:
        return ""
    return txt if txt.lstrip().startswith("<") else f"<p>{txt}</p>"


_SEARCH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "city", "do", "does",
    "for", "from", "have", "how", "i", "in", "is", "it", "many", "much", "my",
    "of", "on", "or", "the", "this", "to", "what", "when", "where", "which",
    "who", "with", "you", "your",
}


def extract_search_terms(query: str) -> list[str]:
    words = [w.strip(".,?!;:\"'()[]{}") for w in (query or "").lower().split()]
    terms = [w for w in words if len(w) >= 2 and w not in _SEARCH_STOPWORDS]
    if not terms and (query or "").strip():
        terms = [(query or "").strip()]
    return terms[:6]


_MAX_AI_DOCUMENT_BYTES = 20 * 1024 * 1024


def read_storage_object_limited(obj, max_bytes: int = _MAX_AI_DOCUMENT_BYTES) -> bytes:
    """Read an object-storage stream with a hard upper bound on bytes read into memory."""
    data = obj.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"Document exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB) for AI extraction")
    return data


def extract_document_text(filename: str, content_type: str, data: bytes, max_chars: int = 12000) -> tuple[str, bool]:
    lower = (filename or "").lower()
    ctype = (content_type or "").lower()
    text = ""
    if lower.endswith(".pdf") or "pdf" in ctype:
        # Imported here: slow to load.
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            chunks = []
            total = 0
            for page in doc:
                t = page.get_text("text") or ""
                chunks.append(t)
                total += len(t)
                if total >= max_chars:
                    break
            text = "\n".join(chunks)
        finally:
            doc.close()
    elif lower.endswith(".docx") or "wordprocessingml" in ctype:
        max_xml_bytes = 10 * 1024 * 1024
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            info = zf.getinfo("word/document.xml")
            if info.file_size > max_xml_bytes:
                raise HTTPException(status_code=400, detail="Document XML exceeds maximum allowed size")
            chunks_buf = bytearray()
            with zf.open(info, "r") as zstream:
                while True:
                    chunk = zstream.read(65536)
                    if not chunk:
                        break
                    chunks_buf.extend(chunk)
                    if len(chunks_buf) > max_xml_bytes:
                        raise HTTPException(status_code=400, detail="Document XML exceeds maximum allowed size")
            xml_bytes = bytes(chunks_buf)
        root = ET.fromstring(xml_bytes)
        text = " ".join(t.strip() for t in root.itertext() if t and t.strip())
    elif lower.endswith((".txt", ".md", ".csv", ".json", ".html", ".xml")) or ctype.startswith("text/"):
        text = data.decode("utf-8", errors="replace")
    else:
        return (f"[Binary file {filename} ({ctype or 'unknown'}, {len(data)} bytes) cannot be extracted as plain text.]", False)
    text = text.strip()
    return (text[:max_chars], len(text) > max_chars)


__all__ = [
    "_MAX_AI_DOCUMENT_BYTES",
    "_PUBLIC_RATE_HITS",
    "_PUBLIC_RATE_LOCK",
    "_SEARCH_STOPWORDS",
    "check_public_ai_rate_limit",
    "extract_document_text",
    "extract_search_terms",
    "find_active_facility",
    "find_cms_record",
    "format_blog_body",
    "read_storage_object_limited",
]
