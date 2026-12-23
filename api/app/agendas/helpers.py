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

"""Staff agenda management and supporting document object storage."""
"""Shared helpers for the agendas package."""
import calendar
import os
import re
from datetime import date
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from psycopg import sql

from ..civic_time import city_timezone
from ..auth import current_user, has_permission
from ..pdf_ua import is_placeholder_alt
from .models import *  # noqa: F401,F403
from .schema import (
    ALLOWED_DOCS,
    DEFAULT_BODIES,
    DEFAULT_CATEGORIES,
    DEFAULT_SECTIONS,
    _SAFE_NAME_RE,
    _TEXT_EXTS,
    _ZIP_EXTS,
)


def _is_agenda_staff(user: dict) -> bool:
    return has_permission(user, "agendas.manage")


def get_staff_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not _is_agenda_staff(user):
        raise HTTPException(status_code=403, detail="Staff access required")
    return user


def get_agenda_viewer_user(request: Request) -> dict:
    """Require someone who may open finalized agendas in the workspace."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not (_is_agenda_staff(user) or has_permission(user, "agendas.view")):
        raise HTTPException(status_code=403, detail="Permission to view agendas required")
    return user


def get_council_or_staff_user(request: Request) -> dict:
    """Require someone who may propose agenda items, or agenda staff."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not (_is_agenda_staff(user) or has_permission(user, "agendas.submit")):
        raise HTTPException(status_code=403, detail="Permission to propose agenda items required")
    return user


_COUNCIL_FINALIZED_WHERE = "(a.finalized_at IS NOT NULL OR LOWER(a.status) LIKE 'finalized%%')"


def _is_council_finalized(conn, agenda_id: int) -> bool:
    """Return True if agenda_id is a finalized agenda."""
    row = conn.execute(
        sql.SQL("SELECT 1 FROM agendas a WHERE a.id = %s AND {}").format(
            sql.SQL(_COUNCIL_FINALIZED_WHERE)
        ),
        (agenda_id,),
    ).fetchone()
    return row is not None


def _final_category_names(conn) -> list[str]:
    """Return the configured category names that mean an agenda is final."""
    row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    return [
        c["name"]
        for c in (row[0] if row and isinstance(row[0], list) else [])
        if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
    ]


def _require_agenda_not_finalized(
    conn,
    agenda_id: int,
    not_found_detail: str = "Agenda not found",
    conflict_detail: str = "This agenda is finalized and cannot be changed. An administrator can reopen it.",
) -> None:
    """Raise 404 if agenda does not exist, or 400 if it is finalized. Locks the agenda row."""
    ag = conn.execute(
        "SELECT status, finalized_at FROM agendas WHERE id = %s FOR UPDATE",
        (agenda_id,),
    ).fetchone()
    if not ag:
        raise HTTPException(status_code=404, detail=not_found_detail)
    ag_status = str(ag[0] or "")
    if ag[1] is not None or ag_status.lower().startswith("finalized") or ag_status in _final_category_names(conn):
        raise HTTPException(status_code=400, detail=conflict_detail)


def _require_minutes_editable(conn, agenda_id: int, user: dict) -> None:
    """Raise 403 if the agenda's minutes are approved and the user is not an administrator."""
    row = conn.execute("SELECT minutes_status FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    if row and row[0] == "approved" and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only an administrator can modify approved minutes")


def _clear_item_minutes(conn, item_id: int) -> str:
    """Drop the outcome recorded for an item that leaves its meeting; return it as text for the log."""
    row = conn.execute(
        "SELECT minutes_action, minutes_vote, minutes_motion_by, minutes_second_by, minutes_notes, minutes_roll_call "
        "FROM agenda_items WHERE id = %s FOR UPDATE",
        (item_id,),
    ).fetchone()
    if not row:
        return ""
    conn.execute(
        "UPDATE agenda_items SET minutes_action = '', minutes_vote = '', minutes_motion_by = '', "
        "minutes_second_by = '', minutes_notes = '', minutes_roll_call = '[]'::jsonb, video_timestamp = '' "
        "WHERE id = %s",
        (item_id,),
    )
    parts = [
        f"{label}: {value}"
        for label, value in zip(("Action", "Vote", "Motion", "Second", "Notes"), row[:5], strict=True)
        if value
    ]
    roll_call = row[5] if isinstance(row[5], list) else []
    if roll_call:
        parts.append("Roll call: " + ", ".join(f"{e.get('member')} {e.get('vote')}" for e in roll_call))
    return "Recorded outcome cleared on move. " + "; ".join(parts) if parts else ""


def _touch_agenda(conn, agenda_id: int, *, mark_amended: bool = True) -> None:
    """Update updated_at and mark finalized agendas as amended when items/docs change."""
    if mark_amended and _is_council_finalized(conn, agenda_id):
        conn.execute(
            "UPDATE agendas SET updated_at = now(), amended_at = now() WHERE id = %s",
            (agenda_id,),
        )
    else:
        conn.execute("UPDATE agendas SET updated_at = now() WHERE id = %s", (agenda_id,))


def _validate_doc(filename: str, data: bytes) -> tuple[str, str]:
    ext = os.path.splitext(filename.lower())[1]
    if ext not in ALLOWED_DOCS:
        raise HTTPException(
            status_code=400,
            detail="Allowed formats: PDF, DOCX, XLSX, PPTX, CSV, PNG, JPG, TXT, MD",
        )
    if ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF")
    if ext in _ZIP_EXTS and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail=f"File is not a valid {ext.upper()[1:]}")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="File is not a valid PNG")
    if ext in (".jpg", ".jpeg") and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="File is not a valid JPEG")
    if ext in _TEXT_EXTS and b"\x00" in data[:4096]:
        raise HTTPException(status_code=400, detail="File is not valid text")
    safe = _SAFE_NAME_RE.sub("_", os.path.basename(filename)).strip("._") or f"doc{ext}"
    return safe, ALLOWED_DOCS[ext]


def _require_image_descriptions(conn, agenda_id: int) -> None:
    """Block publishing while an attached picture has no description to use as its alt text."""
    rows = conn.execute(
        "SELECT i.position, d.title, d.alt_text FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE i.agenda_id = %s AND LOWER(d.filename) ~ '\\.(png|jpe?g)$' ORDER BY i.position, d.position",
        (agenda_id,),
    ).fetchall()
    missing = [f"item {pos} \"{title}\"" for pos, title, alt in rows if is_placeholder_alt(alt)]
    if missing:
        raise HTTPException(
            status_code=400,
            detail="Add an image description before publishing: " + ", ".join(missing[:10]),
        )


def _media_text_problem(media_url: str, media_type: str, transcript: str, confirmed: bool) -> str:
    """Why this recording is not ready for the public, or "" if it is (WCAG 1.2.1, 1.2.2)."""
    if not media_url:
        return ""
    if media_type == "audio":
        if transcript.strip() and confirmed:
            return ""
        return "Add a transcript of the audio recording and confirm that you have checked it, before publishing."
    if confirmed:
        return ""
    return (
        "Confirm that the video recording has accurate captions that you have reviewed "
        "(automatic captions that nobody has checked are not enough), before publishing."
    )


def _media_row(conn, agenda_id: int) -> tuple[str, str, str, bool]:
    row = conn.execute(
        "SELECT media_url, media_type, media_transcript, media_captions_confirmed FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()
    return (row[0] or "", row[1] or "", row[2] or "", bool(row[3])) if row else ("", "", "", False)


def _require_media_accessibility(conn, agenda_id: int) -> None:
    """Block publishing a recording without reviewed captions or a transcript."""
    problem = _media_text_problem(*_media_row(conn, agenda_id))
    if problem:
        raise HTTPException(status_code=400, detail=problem)


def _renumber_items(conn, agenda_id: int) -> None:
    rows = conn.execute(
        "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (agenda_id,),
    ).fetchall()
    for idx, (item_id,) in enumerate(rows, start=1):
        conn.execute(
            "UPDATE agenda_items SET position = %s WHERE id = %s", (idx, item_id)
        )


def _next_item_position(conn, agenda_id: int, section: str) -> int:
    """Position for a new item: after the last one in its section, or else at the end.

    Later items move down to make room.
    """
    # Serialize inserts so two items cannot take the same position.
    conn.execute("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
    if section:
        last = conn.execute(
            "SELECT MAX(position) FROM agenda_items WHERE agenda_id = %s AND section = %s",
            (agenda_id, section),
        ).fetchone()[0]
        if last is not None:
            conn.execute(
                "UPDATE agenda_items SET position = position + 1 WHERE agenda_id = %s AND position > %s",
                (agenda_id, last),
            )
            return last + 1
    return conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
        (agenda_id,),
    ).fetchone()[0]


def _renumber_docs(conn, item_id: int) -> None:
    rows = conn.execute(
        "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (item_id,),
    ).fetchall()
    for idx, (doc_id,) in enumerate(rows, start=1):
        conn.execute(
            "UPDATE agenda_documents SET position = %s WHERE id = %s", (idx, doc_id)
        )


def _log_agenda_event(conn, agenda_id: int, action: str, actor: str = "", note: str = "") -> None:
    conn.execute(
        "INSERT INTO agenda_status_log (agenda_id, action, actor_username, note) "
        "VALUES (%s, %s, %s, %s)",
        (agenda_id, action, actor, note),
    )


def _doc_type_label(filename: str, content_type: str = "") -> str:  # noqa: ARG001
    fname_l = (filename or "").lower()
    if fname_l.endswith(".pdf"):
        return "PDF"
    if fname_l.endswith(".docx"):
        return "DOCX"
    if fname_l.endswith(".xlsx"):
        return "XLSX"
    if fname_l.endswith(".pptx"):
        return "PPTX"
    if fname_l.endswith(".csv"):
        return "CSV"
    if fname_l.endswith(".png"):
        return "PNG"
    if fname_l.endswith((".jpg", ".jpeg")):
        return "JPG"
    return "TEXT"


def _load_agenda(conn, agenda_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, title, body, meeting_date, meeting_time, status, finalized_at, "
        "       created_at, updated_at, minutes_attendance, minutes_notes, "
        "       media_url, media_type, minutes_status, amended_at, "
        "       uploaded_packet_key, uploaded_packet_name, "
        "       uploaded_minutes_key, uploaded_minutes_name, live_item_id, live_board_active, "
        "       media_transcript, media_captions_name, media_captions_confirmed "
        "FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()
    if not row:
        return None

    item_rows = conn.execute(
        "SELECT id, position, title, description, section, presenter, "
        "       recommended_motion, fiscal_impact, revision_status, "
        "       minutes_action, minutes_motion_by, minutes_second_by, minutes_vote, minutes_notes, video_timestamp, "
        "       minutes_roll_call, ordinance_number "
        "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (agenda_id,),
    ).fetchall()
    doc_rows = conn.execute(
        "SELECT d.id, d.agenda_item_id, d.position, d.title, d.filename, "
        "       d.content_type, d.size_bytes, d.sha256, d.created_at, d.object_key, d.alt_text "
        "FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE i.agenda_id = %s ORDER BY d.position, d.id",
        (agenda_id,),
    ).fetchall()

    docs_by_item: dict[int, list[dict]] = {}
    for d in doc_rows:
        fname_l = d[4].lower()
        if fname_l.endswith(".pdf"):
            ext = "PDF"
        elif fname_l.endswith(".docx"):
            ext = "DOCX"
        elif fname_l.endswith(".xlsx"):
            ext = "XLSX"
        elif fname_l.endswith(".pptx"):
            ext = "PPTX"
        elif fname_l.endswith(".csv"):
            ext = "CSV"
        elif fname_l.endswith(".png"):
            ext = "PNG"
        elif fname_l.endswith((".jpg", ".jpeg")):
            ext = "JPG"
        else:
            ext = "TEXT"
        docs_by_item.setdefault(d[1], []).append({
            "id": d[0],
            "position": d[2],
            "title": d[3],
            "filename": d[4],
            "doc_type": ext,
            "content_type": d[5],
            "size_bytes": d[6],
            "sha256": d[7],
            "created_at": d[8].isoformat() if d[8] else None,
            "object_key": d[9],
            "alt_text": d[10],
        })

    log_rows = conn.execute(
        "SELECT id, action, actor_username, note, created_at "
        "FROM agenda_status_log WHERE agenda_id = %s ORDER BY created_at DESC, id DESC",
        (agenda_id,),
    ).fetchall()

    items = [
        {
            "id": it[0],
            "position": it[1],
            "title": it[2],
            "description": it[3],
            "section": it[4],
            "presenter": it[5],
            "recommended_motion": it[6],
            "fiscal_impact": it[7],
            "revision_status": it[8],
            "minutes_action": it[9],
            "minutes_motion_by": it[10],
            "minutes_second_by": it[11],
            "minutes_vote": it[12],
            "minutes_notes": it[13],
            "video_timestamp": it[14],
            "minutes_roll_call": it[15] if isinstance(it[15], list) else [],
            "ordinance_number": it[16] or "",
            "documents": docs_by_item.get(it[0], []),
        }
        for it in item_rows
    ]
    return {
        "id": row[0],
        "title": row[1],
        "body": row[2],
        "meeting_date": row[3].isoformat() if row[3] else None,
        "meeting_time": row[4],
        "status": row[5],
        "finalized_at": row[6].isoformat() if row[6] else None,
        # The city's date, for printing.
        "finalized_date": row[6].astimezone(city_timezone(conn)).date().isoformat() if row[6] else "",
        "created_at": row[7].isoformat() if row[7] else None,
        "updated_at": row[8].isoformat() if row[8] else None,
        "minutes_attendance": row[9],
        "minutes_notes": row[10],
        "media_url": row[11],
        "media_type": row[12],
        "media_transcript": row[21],
        "media_captions_name": row[22],
        "media_captions_confirmed": bool(row[23]),
        "has_transcript": bool(row[23] and row[21]),
        "has_captions": bool(row[23] and row[22]),
        "minutes_status": row[13],
        "amended_at": row[14].isoformat() if row[14] else None,
        "has_uploaded_packet": bool(row[15]),
        "uploaded_packet_key": row[15] or "",
        "uploaded_packet_name": row[16] or "",
        "has_uploaded_minutes": bool(row[17]),
        "uploaded_minutes_key": row[17] or "",
        "uploaded_minutes_name": row[18] or "",
        "live_item_id": row[19],
        "live_board_active": bool(row[20]),
        "items": items,
        "activity_log": [
            {
                "id": lr[0],
                "action": lr[1],
                "actor": lr[2],
                "note": lr[3],
                "created_at": lr[4].isoformat() if lr[4] else None,
            }
            for lr in log_rows
        ],
    }




def _validate_media(media_url: str | None, media_type: str | None) -> tuple[str | None, str | None]:
    if media_url is not None and (
        any(ord(c) < 32 or c == "\x7f" for c in media_url)
        or "\\" in media_url
        or "%5c" in media_url.lower()
    ):
        raise HTTPException(status_code=400, detail="Media URL contains invalid characters")
    url = media_url.strip() if media_url is not None else None
    mtype = media_type.strip().lower() if media_type is not None else None
    if mtype is not None and mtype not in ("", "video", "audio"):
        raise HTTPException(status_code=400, detail="Media type must be video, audio, or blank")
    if url is not None:
        if len(url) > 500:
            raise HTTPException(status_code=400, detail="Media URL cannot exceed 500 characters")
        if url:
            if any(c.isspace() for c in url):
                raise HTTPException(status_code=400, detail="Media URL cannot contain whitespace")
            parsed = urlsplit(url)
            if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                raise HTTPException(status_code=400, detail="Media URL must be a valid http:// or https:// URL")
        if not url and mtype is None:
            mtype = ""
        elif url and (mtype is None or mtype == ""):
            mtype = "video"
    return url, mtype



DEFAULT_THEME_COLORS = {
    "theme_primary": "#2563eb",
    "theme_secondary": "#1d4ed8",
    "theme_tint": "#e6f0ff",
    "theme_bg": "#f3f5f8",
    "theme_surface": "#ffffff",
    "theme_header_bg": "#ffffff",
    "theme_footer_bg": "",
}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _validate_hex_color(value: str, fallback: str, label: str) -> str:
    clean = (value or "").strip()
    if not clean:
        return fallback
    if not _HEX_COLOR_RE.match(clean):
        raise HTTPException(status_code=400, detail=f"{label} must be a 6-digit hex color like #2d4a2d")
    return clean.lower()


def _load_preferences(conn) -> dict:
    row = conn.execute(
        "SELECT include_item_cover_sheets, include_page_numbers, "
        "       city_name, meeting_location, meeting_time, other_notes, "
        "       footer_disclosures, bodies, city_logo_key, sections, categories, "
        "       city_title, posting_notice_hours, "
        "       alert_enabled, alert_level, alert_title, alert_message, alert_link_url, alert_link_label, "
        "       footer_text, city_website_url, city_website_label, "
        "       theme_primary, theme_secondary, theme_tint, theme_bg, theme_surface, theme_header_bg, "
        "       directory_url, directory_label, home_heading, home_intro_body, "
        "       home_blog_enabled, home_blog_count, home_blog_style, home_blog_position, home_blog_heading, "
        "       home_hidden_cards, hero_image_key, theme_footer_bg, footer_important_numbers "
        "FROM agenda_preferences WHERE id = 1"
    ).fetchone()
    if not row:
        return {
            "include_item_cover_sheets": True,
            "include_page_numbers": True,
            "city_title": "",
            "city_name": "",
            "meeting_location": "",
            "meeting_time": "",
            "other_notes": "",
            "footer_disclosures": "",
            "bodies": list(DEFAULT_BODIES),
            "sections": list(DEFAULT_SECTIONS),
            "categories": [dict(c) for c in DEFAULT_CATEGORIES],
            "posting_notice_hours": 72,
            "alert_enabled": False,
            "alert_level": "danger",
            "alert_title": "",
            "alert_message": "",
            "alert_link_url": "",
            "alert_link_label": "",
            "footer_text": "",
            "footer_important_numbers": "",
            "city_website_url": "",
            "city_website_label": "",
            "directory_url": "",
            "directory_label": "",
            "home_heading": "",
            "home_intro_body": "",
            "home_blog_enabled": True,
            "home_blog_count": 3,
            "home_blog_style": "cards",
            "home_blog_position": "below_services",
            "home_blog_heading": "",
            "home_hidden_cards": [],
            **DEFAULT_THEME_COLORS,
            "city_logo_key": "",
            "has_city_logo": False,
            "hero_image_key": "",
            "has_hero_image": False,
        }
    logo_key = row[8] or ""
    hero_key = row[38] or ""
    raw_cats = row[10] if row[10] else DEFAULT_CATEGORIES
    cats = [
        {"name": str(c.get("name", "")).strip(), "warn_on_leave": bool(c.get("warn_on_leave", False))}
        for c in raw_cats
        if isinstance(c, dict) and str(c.get("name", "")).strip()
    ]
    if not cats:
        cats = [dict(c) for c in DEFAULT_CATEGORIES]
    blog_count = max(1, min(20, int(row[33]) if row[33] is not None else 3))
    blog_style = row[34] if row[34] in ("cards", "full") else "cards"
    blog_pos = row[35] if row[35] in ("above_services", "below_services") else "below_services"
    return {
        "include_item_cover_sheets": bool(row[0]),
        "include_page_numbers": bool(row[1]),
        "city_title": row[11] or "",
        "city_name": row[2],
        "meeting_location": row[3],
        "meeting_time": row[4],
        "other_notes": row[5],
        "footer_disclosures": row[6],
        "bodies": list(row[7]) if row[7] else list(DEFAULT_BODIES),
        "sections": list(row[9]) if row[9] is not None else list(DEFAULT_SECTIONS),
        "categories": cats,
        "posting_notice_hours": int(row[12]) if row[12] is not None else 72,
        "alert_enabled": bool(row[13]),
        "alert_level": row[14] or "danger",
        "alert_title": row[15] or "",
        "alert_message": row[16] or "",
        "alert_link_url": row[17] or "",
        "alert_link_label": row[18] or "",
        "footer_text": row[19] or "",
        "footer_important_numbers": row[40] or "",
        "city_website_url": row[20] or "",
        "city_website_label": row[21] or "",
        "theme_primary": row[22] or DEFAULT_THEME_COLORS["theme_primary"],
        "theme_secondary": row[23] or DEFAULT_THEME_COLORS["theme_secondary"],
        "theme_tint": row[24] or DEFAULT_THEME_COLORS["theme_tint"],
        "theme_bg": row[25] or DEFAULT_THEME_COLORS["theme_bg"],
        "theme_surface": row[26] or DEFAULT_THEME_COLORS["theme_surface"],
        "theme_header_bg": row[27] or DEFAULT_THEME_COLORS["theme_header_bg"],
        "theme_footer_bg": row[39] or "",
        "directory_url": row[28] or "",
        "directory_label": row[29] or "",
        "home_heading": row[30] or "",
        "home_intro_body": row[31] or "",
        "home_blog_enabled": True if row[32] is None else bool(row[32]),
        "home_blog_count": blog_count,
        "home_blog_style": blog_style,
        "home_blog_position": blog_pos,
        "home_blog_heading": row[36] or "",
        "home_hidden_cards": list(row[37]) if row[37] else [],
        "city_logo_key": logo_key,
        "has_city_logo": bool(logo_key),
        "hero_image_key": hero_key,
        "has_hero_image": bool(hero_key),
    }




def _add_months(d: date, months: int) -> date:
    month_idx = (d.month - 1) + months
    year = d.year + month_idx // 12
    month = (month_idx % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, max_day))


def _advance_due_date(
    d: date | None, recurrence: str, recurrence_month: int | None, today: date
) -> date | None:
    base = d or today
    if recurrence == "monthly":
        return _add_months(base, 1)
    if recurrence == "quarterly":
        return _add_months(base, 3)
    if recurrence == "yearly":
        return _add_months(base, 12)
    if recurrence == "first_agenda_month" and recurrence_month:
        next_year = base.year + (1 if base.month >= recurrence_month else 0)
        return date(next_year, recurrence_month, 1)
    return d


