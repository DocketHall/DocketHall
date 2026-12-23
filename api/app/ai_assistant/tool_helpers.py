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

from ..auth.roles import has_permission
from ..auth.config import is_demo_mode
from ..rate_limit import get_client_ip, rate_limiter
from ..module_parts import AssistantTool
from ..registry import (
    find_assistant_tool,
    get_all_registered_modules,
    is_feature_enabled,
    is_module_enabled,
    is_public_card_enabled,
)
from ..slugs import slugify


from .providers import load_external_search_urls
from .declarations import _PUBLIC_TOOL_NAMES, _TOOL_ACCESS, _TOOL_DECLARATIONS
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


_SECONDARY_TOOL_ACCESS: dict[str, tuple[str, tuple[str, ...]]] = {
    "push_permit_to_agenda": ("agendas", ("agendas.manage",)),
    "archive_item_to_records": ("records", ("records.manage",)),
    # The contractor and compliance pages use the permits API, which needs permits.manage.
    "list_contractor_licenses": ("permits", ("permits.manage",)),
    "add_contractor_license": ("permits", ("permits.manage",)),
    "update_contractor_license": ("permits", ("permits.manage",)),
    "list_compliance_programs": ("permits", ("permits.manage",)),
    "create_compliance_program": ("permits", ("permits.manage",)),
    "record_compliance_inspection": ("permits", ("permits.manage",)),
}

# As in the permits API: staff can read the inspection queue while either feature is on.
_INSPECTION_TOOL_FEATURES: dict[str, tuple[str, ...]] = {
    "list_inspections": ("inspections", "field_inspector"),
    "schedule_inspection": ("inspections",),
    "update_inspection": ("inspections",),
}


# A tool that works on a switched-off feature is not offered.
_TOOL_FEATURES: dict[str, tuple[str, str]] = {
    name: (module, feature)
    for module, feature, names in (
        ("agendas", "backlog", ("create_todo", "update_todo", "list_backlog_todos", "assign_todo_to_agenda")),
        ("reservations", "reservations", (
            "list_facilities", "create_facility", "create_facility_reservation",
            "list_facility_reservations", "decide_facility_reservation",
        )),
        ("communications", "blog", ("create_blog_post", "list_blog_posts", "update_blog_post")),
        ("complaints", "work_orders", ("create_work_order", "list_work_orders", "update_work_order")),
        ("licensing", "contractors", ("add_contractor_license", "list_contractor_licenses", "update_contractor_license")),
        ("licensing", "compliance_programs", (
            "list_compliance_programs", "create_compliance_program", "record_compliance_inspection",
        )),
        ("records", "foia_requests", ("list_foia_requests", "update_foia_request")),
    )
    for name in names
}

_PUBLIC_TOOL_CARDS: dict[str, str] = {
    "search_city_code": "codification",
    "get_city_code_section": "codification",
    "search_directory": "directory",
    "list_faqs": "directory",
    "list_calendar_events": "calendar",
    "list_facilities": "reservations",
    "list_forms": "forms",
    "list_agendas": "agendas",
    "search_agendas": "agendas",
    "get_agenda_details": "agendas",
    "list_notices": "notices",
    "list_blog_posts": "blog",
    "list_pages": "pages",
    "search_records": "records",
}


_DEMO_BLOCKED_TOOLS = frozenset({
    "search_external_website",
    "toggle_module",
    "update_branding",
    "update_urgent_alert",
    "delete_calendar_event",
    "update_user_role",
    "delete_agenda_item",
    "merge_agenda_items",
    "archive_item_to_records",
    # Published content and official records: their REST routes are closed in Demo Mode too.
    "create_notice",
    "update_notice",
    "create_blog_post",
    "update_blog_post",
    "create_page",
    "update_page",
    "create_form",
    "update_form",
    "create_directory_entry",
    "update_directory_entry",
    "create_faq",
    "update_faq",
    "create_calendar_event",
    "update_calendar_event",
    "create_facility",
    "decide_facility_reservation",
    "create_public_record",
    "update_public_record",
    "update_foia_request",
    "create_code_chapter",
    "create_code_section",
    "update_code_section",
    "add_agenda_item_attachment",
    "add_contractor_license",
    "update_contractor_license",
})


def _check_module_tool(module_id: str, tool: AssistantTool, user: dict) -> str | None:
    """The same checks for a tool that a module supplies. These are for staff only."""
    if tool.changes_data and is_demo_mode():
        return f"'{tool.name}' is disabled in Demo Mode."
    if not is_module_enabled(module_id):
        return f"The '{module_id}' module is currently disabled."
    if tool.feature and not is_feature_enabled(module_id, tool.feature):
        return f"'{tool.name}' belongs to a feature that is turned off in Manage Modules."
    if user.get("role") == "public" or not any(has_permission(user, p) for p in tool.permissions):
        return f"Insufficient permissions for '{tool.name}' (requires one of: {', '.join(tool.permissions)})."
    return None


def check_tool_access(name: str, user: dict) -> str | None:  # noqa: C901, PLR0912
    """Return None if user may run tool `name`, otherwise a human-readable denial reason."""
    policy = _TOOL_ACCESS.get(name)
    if policy is None and (found := find_assistant_tool(name)):
        return _check_module_tool(*found, user)
    if policy is None:
        return f"Unknown or unauthorized tool: {name}"
    if is_demo_mode() and name in _DEMO_BLOCKED_TOOLS:
        return f"'{name}' is disabled in Demo Mode."
    mod_id, perms = policy
    if mod_id and not is_module_enabled(mod_id):
        return f"The '{mod_id}' module is currently disabled."
    if name == "read_permit_document" and not is_feature_enabled("ai_assistant", "permit_document_reading"):
        return "Permit attachment reading is disabled in Modules -> Ask City Hall (AI)."
    features = _INSPECTION_TOOL_FEATURES.get(name)
    if features and not any(is_feature_enabled("permits", f) for f in features):
        return "Permit inspections are disabled in Modules -> City Permitting."
    switch = _TOOL_FEATURES.get(name)
    if switch and not is_feature_enabled(*switch):
        return f"'{name}' belongs to a feature that is turned off in Manage Modules."
    if user.get("role") == "public":
        if name not in _PUBLIC_TOOL_NAMES:
            return "This tool is not available on the public portal."
        card_id = _PUBLIC_TOOL_CARDS.get(name)
        if card_id and not is_public_card_enabled(card_id):
            return f"The '{card_id}' section is currently hidden on the public portal."
        return None
    if "__admin__" in perms:
        if user.get("role") != "admin":
            return "Administrator access is required for this action."
        return None
    if perms and not any(has_permission(user, p) for p in perms):
        return f"Insufficient permissions for '{name}' (requires one of: {', '.join(perms)})."
    sec_policy = _SECONDARY_TOOL_ACCESS.get(name)
    if sec_policy is not None:
        sec_mod, sec_perms = sec_policy
        if sec_mod and not is_module_enabled(sec_mod):
            return f"The '{sec_mod}' module is currently disabled."
        if sec_perms and not any(has_permission(user, p) for p in sec_perms):
            return f"Insufficient permissions for '{name}' (requires one of: {', '.join(sec_perms)})."
    return None


def allowed_tools_for_user(user: dict) -> list[dict]:
    has_ext = (not is_demo_mode()) and bool(load_external_search_urls())
    of_modules = [tool.declaration for m in get_all_registered_modules() for tool in m.assistant_tools]
    return [
        decl for decl in (*_TOOL_DECLARATIONS, *of_modules)
        if check_tool_access(decl["name"], user) is None
        and (decl["name"] != "search_external_website" or has_ext)
    ]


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
    "allowed_tools_for_user",
    "check_public_ai_rate_limit",
    "check_tool_access",
    "extract_document_text",
    "extract_search_terms",
    "find_active_facility",
    "find_cms_record",
    "format_blog_body",
    "read_storage_object_limited",
]
