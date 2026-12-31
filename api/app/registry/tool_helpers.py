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

"""What modules use to write their assistant tools: reading arguments, finding records, and running what a screen runs."""
from __future__ import annotations

import io
import zipfile

from defusedxml import ElementTree as ET
from fastapi import HTTPException
from psycopg import sql
from pydantic import BaseModel, ValidationError

from ..values.dates import date_text
from ..saving.ask_first import AskFirst
from ..audit import record_event
from ..auth.roles import has_permission
from ..db import pool
from ..values.field_errors import REQUIRED_IN_WORDS, error_text, first_problem
from .module_parts import PublicSection
from ..values.money import cents_above_zero, format_cents
from ..processes.separate_process import WORKER, run_job
from . import is_public_card_enabled
from ..db.rows import Conn, Row
from ..values.slugs import slugify
from .tool_call import ToolAction, ToolResult
from ..text.untrusted_text import storable_text

MAX_ASSISTANT_CENTS = 100_000_000  # $1,000,000: more is a slip, not an amount to charge from a chat

# What the assistant may call the result of an inspection.
INSPECTION_RESULT_ALIASES = {"pass": "passed", "fail": "failed"}


def section_is_open(section: PublicSection, user: dict) -> bool:
    """Whether the screens show this person a section: the public site does, or a staff screen does while it is hidden."""
    return any(has_permission(user, p) for p in section.staff) or is_public_card_enabled(section.card)


def require_screen_limits(model: type[BaseModel], **values) -> None:
    """Refuse values the screen's request model would refuse, such as text that is too long."""
    try:
        model(**values)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=first_problem(exc)) from None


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
        text = run_job(WORKER, "plain_text", data, max_chars=max_chars)[0]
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
        text = storable_text(data.decode("utf-8", errors="replace"))
    else:
        return (f"[Binary file {filename} ({ctype or 'unknown'}, {len(data)} bytes) cannot be extracted as plain text.]", False)
    text = text.strip()
    return (text[:max_chars], len(text) > max_chars)


def text_arg(args: dict, key: str, default: str = "") -> str:
    return str(args.get(key) or "").strip() or default


def sent_args(args: dict, *keys: str) -> dict[str, str]:
    """The named text arguments that were sent, including ones sent empty to clear a field."""
    return {k: str(args[k]).strip() for k in keys if args.get(k) is not None}


def sent_flags(args: dict, *keys: str) -> dict[str, bool]:
    return {k: bool(args[k]) for k in keys if args.get(k) is not None}


def date_arg(args: dict, key: str) -> str:
    return date_text(text_arg(args, key), f"{key} must be a valid YYYY-MM-DD date")


def cents_arg(args: dict, key: str) -> int:
    """The cents of an amount the assistant must give, as its user would type it."""
    try:
        cents = cents_above_zero(args.get(key))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{key}: {exc}") from None
    if cents > MAX_ASSISTANT_CENTS:
        raise HTTPException(status_code=400, detail=f"{key} must be at most {format_cents(MAX_ASSISTANT_CENTS)}")
    return cents


def id_by_number(table: str, column: str, number: str, label: str) -> int:
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT id FROM {} WHERE UPPER({}) = UPPER(%s)").format(sql.Identifier(table), sql.Identifier(column)),
            (number,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"{label} {number} not found")
    return row["id"]


def require_new_title(table: str, title: str, kind: str, update_tool: str, *, has_slug: bool) -> None:
    """Creating never edits or publishes something that is already there."""
    if not title:
        raise HTTPException(status_code=400, detail=f"title: {REQUIRED_IN_WORDS}")
    with pool.connection() as conn:
        found = find_cms_record(conn, table, None, title, has_slug=has_slug)
    if found:
        raise HTTPException(
            status_code=409,
            detail=f"A {kind} titled '{found['title']}' already exists (ID {found['id']}). Use {update_tool} to change or publish it.",
        )


def require_cms_record(table: str, rec_id, title: str, kind: str, list_tool: str, *, has_slug: bool) -> int:
    with pool.connection() as conn:
        found = find_cms_record(conn, table, rec_id, title, has_slug=has_slug)
    if not found:
        raise HTTPException(
            status_code=404, detail=f"{kind} not found. Use {list_tool} to find its ID or exact title."
        )
    return found["id"]


def rest_action(name: str, work: ToolAction) -> ToolAction:
    """For ``AssistantTool.action``: do what a screen's request does, and report a refusal as a plain error message.

    Checks, notifications and history then cannot differ between the assistant and the app. ``work`` manages its own
    database connection, because some steps must happen after the commit.
    """

    def run(args: dict, user: dict) -> ToolResult:
        try:
            result, card = work(args, user)
        except AskFirst:
            raise  # not refused: the person who confirms the action answers the question
        except HTTPException as exc:
            return {"ok": False, "error": error_text(exc)}, None
        except ValidationError as exc:
            return {"ok": False, "error": first_problem(exc)}, None
        if card:
            card = {"tool": name, **card}
            record_event(user["username"], f"ai.{name}", "ai_tool", "", card["summary"])
        return result, card

    return run
