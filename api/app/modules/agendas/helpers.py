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
import os
import re
from datetime import date
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from psycopg import sql

from ...dates import add_months
from ...civic_time import city_timezone
from ...auth.sessions import current_user
from ...auth.roles import has_permission
from ...pdf.ua import is_placeholder_alt
from ...rows import Conn, returned_row
from ...site_settings.queries import load_city_name, load_site_settings
from .office_files import MAX_PART_BYTES, MAX_PARTS, MAX_TOTAL_BYTES, OfficeFileTooLarge, is_readable_office_file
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


# What people who do not manage agendas may see. Both name the agendas table "a".
AGENDA_IS_FINALIZED = "(a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized'))"
MINUTES_ARE_APPROVED = "COALESCE(a.minutes_status, 'draft') = 'approved'"


def is_council_finalized(conn: Conn, agenda_id: int) -> bool:
    """Return True if agenda_id is a finalized agenda."""
    row = conn.execute(
        sql.SQL("SELECT 1 FROM agendas a WHERE a.id = %s AND {}").format(
            sql.SQL(AGENDA_IS_FINALIZED)
        ),
        (agenda_id,),
    ).fetchone()
    return row is not None


def first_category_name(conn: Conn) -> str:
    """The status a new agenda starts with: the city's first category."""
    row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    categories = row["categories"] if row and isinstance(row["categories"], list) else []
    first = categories[0] if categories else None
    return (first.get("name") if isinstance(first, dict) else "") or "In Progress"


def final_category_names(conn: Conn) -> list[str]:
    """Return the configured category names that mean an agenda is final."""
    row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    return [
        c["name"]
        for c in (row["categories"] if row and isinstance(row["categories"], list) else [])
        if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
    ]


def require_agenda_not_finalized(
    conn: Conn,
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
    ag_status = str(ag["status"] or "")
    if ag["finalized_at"] is not None or ag_status.lower().startswith("finalized") or ag_status in final_category_names(conn):
        raise HTTPException(status_code=400, detail=conflict_detail)


def require_minutes_editable(conn: Conn, agenda_id: int, user: dict) -> None:
    """Raise 403 if the agenda's minutes are approved and the user is not an administrator."""
    row = conn.execute("SELECT minutes_status FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    if row and row["minutes_status"] == "approved" and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only an administrator can modify approved minutes")


def clear_item_minutes(conn: Conn, item_id: int) -> str:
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
    roll_call = row["minutes_roll_call"] if isinstance(row["minutes_roll_call"], list) else []
    if roll_call:
        parts.append("Roll call: " + ", ".join(f"{e.get('member')} {e.get('vote')}" for e in roll_call))
    return "Recorded outcome cleared on move. " + "; ".join(parts) if parts else ""


def touch_agenda(conn: Conn, agenda_id: int, *, mark_amended: bool = True) -> None:
    """Update updated_at and mark finalized agendas as amended when items/docs change."""
    if mark_amended and is_council_finalized(conn, agenda_id):
        conn.execute(
            "UPDATE agendas SET updated_at = now(), amended_at = now() WHERE id = %s",
            (agenda_id,),
        )
    else:
        conn.execute("UPDATE agendas SET updated_at = now() WHERE id = %s", (agenda_id,))


def _require_office_file_for_packet(ext: str, data: bytes) -> None:
    """Refuse a Word, Excel or PowerPoint file that the packet could not show."""
    try:
        readable = is_readable_office_file(ext, data)
    except OfficeFileTooLarge as exc:
        raise HTTPException(
            status_code=400,
            detail=(
                f"This file is too large to show in the packet. Unpacked, it can hold up to {MAX_TOTAL_BYTES // 1024**2} MB in all, "
                f"{MAX_PART_BYTES // 1024**2} MB for one picture or other part, and {MAX_PARTS} parts. "
                "Compress its pictures, remove any video or sound, or split it, and upload it again. You can also save it as a PDF and upload that."
            ),
        ) from exc
    if not readable:
        raise HTTPException(
            status_code=400,
            detail="This file is damaged and could not be read. Open it in the program that made it, save a new copy and upload that.",
        )


def validate_doc(filename: str, data: bytes) -> tuple[str, str]:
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
    if ext in _ZIP_EXTS:
        _require_office_file_for_packet(ext, data)
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="File is not a valid PNG")
    if ext in (".jpg", ".jpeg") and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="File is not a valid JPEG")
    if ext in _TEXT_EXTS and b"\x00" in data[:4096]:
        raise HTTPException(status_code=400, detail="File is not valid text")
    safe = _SAFE_NAME_RE.sub("_", os.path.basename(filename)).strip("._") or f"doc{ext}"
    return safe, ALLOWED_DOCS[ext]


def require_image_descriptions(conn: Conn, agenda_id: int) -> None:
    """Block publishing while an attached picture has no description to use as its alt text."""
    rows = conn.execute(
        "SELECT i.position, d.title, d.alt_text FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id "
        "WHERE i.agenda_id = %s AND LOWER(d.filename) ~ '\\.(png|jpe?g)$' ORDER BY i.position, d.position",
        (agenda_id,),
    ).fetchall()
    missing = [f"item {r['position']} \"{r['title']}\"" for r in rows if is_placeholder_alt(r["alt_text"])]
    if missing:
        raise HTTPException(
            status_code=400,
            detail="Add an image description before publishing: " + ", ".join(missing[:10]),
        )


def media_text_problem(media_url: str, media_type: str, transcript: str, confirmed: bool) -> str:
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


def media_row(conn: Conn, agenda_id: int) -> tuple[str, str, str, bool]:
    row = conn.execute(
        "SELECT media_url, media_type, media_transcript, media_captions_confirmed FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()
    return (row["media_url"] or "", row["media_type"] or "", row["media_transcript"] or "", bool(row["media_captions_confirmed"])) if row else ("", "", "", False)


def require_media_accessibility(conn: Conn, agenda_id: int) -> None:
    """Block publishing a recording without reviewed captions or a transcript."""
    problem = media_text_problem(*media_row(conn, agenda_id))
    if problem:
        raise HTTPException(status_code=400, detail=problem)


def renumber_items(conn: Conn, agenda_id: int) -> None:
    rows = conn.execute(
        "SELECT id FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (agenda_id,),
    ).fetchall()
    for idx, r in enumerate(rows, start=1):
        conn.execute(
            "UPDATE agenda_items SET position = %s WHERE id = %s", (idx, r["id"])
        )


_ADJOURNMENT = re.compile(r"\s*(motion to\s+)?adjourn(ment)?\b", re.IGNORECASE)


def next_item_position(conn: Conn, agenda_id: int, section: str, title: str) -> int:
    """Position for a new item: after the last one in its section, or else at the end.

    An item that would follow the adjournment goes just before it. Later items move down to make room.
    """
    # Serialize inserts so two items cannot take the same position.
    conn.execute("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
    position = _section_or_agenda_end(conn, agenda_id, section)
    last = conn.execute(
        "SELECT position, title FROM agenda_items WHERE agenda_id = %s ORDER BY position DESC, id DESC LIMIT 1",
        (agenda_id,),
    ).fetchone()
    if not last or position <= last["position"]:  # harmless: nothing is ever given the last item's own position
        return position
    if not _ADJOURNMENT.match(last["title"]) or _ADJOURNMENT.match(title):
        return position
    conn.execute(
        "UPDATE agenda_items SET position = position + 1 WHERE agenda_id = %s AND position >= %s",
        (agenda_id, last["position"]),
    )
    return last["position"]


def _section_or_agenda_end(conn: Conn, agenda_id: int, section: str) -> int:
    if section:
        last = returned_row(conn.execute(
            "SELECT MAX(position) FROM agenda_items WHERE agenda_id = %s AND section = %s",
            (agenda_id, section),
        ))[0]
        if last is not None:
            conn.execute(
                "UPDATE agenda_items SET position = position + 1 WHERE agenda_id = %s AND position > %s",
                (agenda_id, last),
            )
            return last + 1
    return returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s",
        (agenda_id,),
    ))[0]


def renumber_docs(conn: Conn, item_id: int) -> None:
    rows = conn.execute(
        "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
        (item_id,),
    ).fetchall()
    for idx, r in enumerate(rows, start=1):
        conn.execute(
            "UPDATE agenda_documents SET position = %s WHERE id = %s", (idx, r["id"])
        )


def log_agenda_event(conn: Conn, agenda_id: int, action: str, actor: str = "", note: str = "") -> None:
    conn.execute(
        "INSERT INTO agenda_status_log (agenda_id, action, actor_username, note) "
        "VALUES (%s, %s, %s, %s)",
        (agenda_id, action, actor, note),
    )


def doc_type_label(filename: str) -> str:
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


def load_agenda(conn: Conn, agenda_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, title, body, meeting_date, meeting_time, status, finalized_at, "
        "       created_at, updated_at, minutes_attendance, minutes_notes, "
        "       media_url, media_type, minutes_status, amended_at, "
        "       uploaded_packet_key, uploaded_packet_name, "
        "       uploaded_minutes_key, uploaded_minutes_name, live_item_id, live_board_active, "
        "       media_transcript, media_captions_name, media_captions_confirmed, scheduled_publish_at "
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
        fname_l = d["filename"].lower()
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
        docs_by_item.setdefault(d["agenda_item_id"], []).append({
            "id": d["id"],
            "position": d["position"],
            "title": d["title"],
            "filename": d["filename"],
            "doc_type": ext,
            "content_type": d["content_type"],
            "size_bytes": d["size_bytes"],
            "sha256": d["sha256"],
            "created_at": d["created_at"].isoformat() if d["created_at"] else None,
            "object_key": d["object_key"],
            "alt_text": d["alt_text"],
        })

    log_rows = conn.execute(
        "SELECT id, action, actor_username, note, created_at "
        "FROM agenda_status_log WHERE agenda_id = %s ORDER BY created_at DESC, id DESC",
        (agenda_id,),
    ).fetchall()

    items = [
        {
            "id": it["id"],
            "position": it["position"],
            "title": it["title"],
            "description": it["description"],
            "section": it["section"],
            "presenter": it["presenter"],
            "recommended_motion": it["recommended_motion"],
            "fiscal_impact": it["fiscal_impact"],
            "revision_status": it["revision_status"],
            "minutes_action": it["minutes_action"],
            "minutes_motion_by": it["minutes_motion_by"],
            "minutes_second_by": it["minutes_second_by"],
            "minutes_vote": it["minutes_vote"],
            "minutes_notes": it["minutes_notes"],
            "video_timestamp": it["video_timestamp"],
            "minutes_roll_call": it["minutes_roll_call"] if isinstance(it["minutes_roll_call"], list) else [],
            "ordinance_number": it["ordinance_number"] or "",
            "documents": docs_by_item.get(it["id"], []),
        }
        for it in item_rows
    ]
    return {
        "id": row["id"],
        "title": row["title"],
        "body": row["body"],
        "meeting_date": row["meeting_date"].isoformat() if row["meeting_date"] else None,
        "meeting_time": row["meeting_time"],
        "status": row["status"],
        "finalized_at": row["finalized_at"].isoformat() if row["finalized_at"] else None,
        # The city's date, for printing.
        "finalized_date": row["finalized_at"].astimezone(city_timezone(conn)).date().isoformat() if row["finalized_at"] else "",
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "minutes_attendance": row["minutes_attendance"],
        "minutes_notes": row["minutes_notes"],
        "media_url": row["media_url"],
        "media_type": row["media_type"],
        "media_transcript": row["media_transcript"],
        "media_captions_name": row["media_captions_name"],
        "media_captions_confirmed": bool(row["media_captions_confirmed"]),
        "has_transcript": bool(row["media_captions_confirmed"] and row["media_transcript"]),
        "has_captions": bool(row["media_captions_confirmed"] and row["media_captions_name"]),
        "minutes_status": row["minutes_status"],
        "amended_at": row["amended_at"].isoformat() if row["amended_at"] else None,
        "has_uploaded_packet": bool(row["uploaded_packet_key"]),
        "uploaded_packet_key": row["uploaded_packet_key"] or "",
        "uploaded_packet_name": row["uploaded_packet_name"] or "",
        "has_uploaded_minutes": bool(row["uploaded_minutes_key"]),
        "uploaded_minutes_key": row["uploaded_minutes_key"] or "",
        "uploaded_minutes_name": row["uploaded_minutes_name"] or "",
        "live_item_id": row["live_item_id"],
        "live_board_active": bool(row["live_board_active"]),
        "scheduled_publish_at": row["scheduled_publish_at"].isoformat() if row["scheduled_publish_at"] else None,
        "items": items,
        "activity_log": [
            {
                "id": lr["id"],
                "action": lr["action"],
                "actor": lr["actor_username"],
                "note": lr["note"],
                "created_at": lr["created_at"].isoformat() if lr["created_at"] else None,
            }
            for lr in log_rows
        ],
    }




def validate_media(media_url: str | None, media_type: str | None) -> tuple[str | None, str | None]:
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



def load_preferences(conn: Conn) -> dict:
    """The agenda settings together with the site settings that agendas print, such as the logo."""
    return {**load_site_settings(conn), "city_name": load_city_name(conn), **_load_agenda_settings(conn)}


def _load_agenda_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT include_item_cover_sheets, include_page_numbers, "
        "       meeting_location, meeting_time, other_notes, "
        "       footer_disclosures, bodies, sections, categories, posting_notice_hours "
        "FROM agenda_preferences WHERE id = 1"
    ).fetchone()
    if not row:
        return {
            "include_item_cover_sheets": True,
            "include_page_numbers": True,
            "meeting_location": "",
            "meeting_time": "",
            "other_notes": "",
            "footer_disclosures": "",
            "bodies": list(DEFAULT_BODIES),
            "sections": list(DEFAULT_SECTIONS),
            "categories": [dict(c) for c in DEFAULT_CATEGORIES],
            "posting_notice_hours": 72,
        }
    raw_cats = row["categories"] if row["categories"] else DEFAULT_CATEGORIES
    cats = [
        {"name": str(c.get("name", "")).strip(), "warn_on_leave": bool(c.get("warn_on_leave", False))}
        for c in raw_cats
        if isinstance(c, dict) and str(c.get("name", "")).strip()
    ]
    if not cats:
        cats = [dict(c) for c in DEFAULT_CATEGORIES]
    return {
        "include_item_cover_sheets": bool(row["include_item_cover_sheets"]),
        "include_page_numbers": bool(row["include_page_numbers"]),
        "meeting_location": row["meeting_location"],
        "meeting_time": row["meeting_time"],
        "other_notes": row["other_notes"],
        "footer_disclosures": row["footer_disclosures"],
        "bodies": list(row["bodies"]) if row["bodies"] else list(DEFAULT_BODIES),
        "sections": list(row["sections"]) if row["sections"] is not None else list(DEFAULT_SECTIONS),
        "categories": cats,
        "posting_notice_hours": int(row["posting_notice_hours"]) if row["posting_notice_hours"] is not None else 72,
    }


def advance_due_date(
    d: date | None, recurrence: str, recurrence_month: int | None, today: date
) -> date | None:
    base = d or today
    if recurrence == "monthly":
        return add_months(base, 1)
    if recurrence == "quarterly":
        return add_months(base, 3)
    if recurrence == "yearly":
        return add_months(base, 12)
    if recurrence == "first_agenda_month" and recurrence_month:
        next_year = base.year + (1 if base.month >= recurrence_month else 0)
        return date(next_year, recurrence_month, 1)
    return d
