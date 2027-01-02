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

"""Bringing in the files of meetings from before the city used DocketHall: many at once, one request for each.

The names of the files suggest the meeting, a person corrects that, and each file then goes to the agenda of its
meeting, which is started as a draft if there is none. Nothing here publishes, sends email, or replaces a file.
"""
from __future__ import annotations

from datetime import date
import hashlib
import io
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row
from ...pdf.ocr import extract_pdf_document
from ...pdf_accessibility import companions as pdf_companions
from ...refusals import Conflict, Refusal
from ...storage import AGENDA_ARCHIVE, document_bucket, document_storage, read_upload, staged_object
from ...tenancy import tenant_object_key
from ...values.bounded_types import TypedDay
from ...values.civic_time import city_today
from ...values.dates import in_words
from ...values.field_errors import field_error
from . import item_document_queries, meeting_queries, past_meeting_queries, pdf_sizes, queries, scan_queue
from .agenda_pdf.doc_renderers import escape_html, html_to_pdf_bytes, render_docx_body_html
from .file_names import HEADING, LOOKS_CLOSED, OLD_WORD_FILE, NameReading, heading_day, is_special, looks_closed, read_heading, read_name
from .finality import is_final
from .helpers import get_staff_user, load_preferences, log_agenda_event, touch_agenda, validate_doc
from .models import PastFileNamesIn
from .schema import extract_pdf_text
from .services import require_configured_body
from .staff_answers import PastFileGuessesOut, PastFileGuessOut, PastFileImportedOut
from .starting import first_category
from .values import PastFileKind

router = APIRouter()

# The agenda item that holds the parts of a packet, and Word files.
ATTACHED_TO = "Meeting documents"
_FROM_WORD = "The Word file was made into a PDF. Open the minutes and compare them with the file."
_HIDES = "Residents get the uploaded packet PDF, and not the items and files of this agenda."


@router.post("/past-meetings/read-names", response_model=PastFileGuessesOut)
def read_past_file_names(body: PastFileNamesIn, _: dict = Depends(get_staff_user)):
    """What the names of these files say. Nothing is saved."""
    with pool.connection() as conn:
        bodies, today = load_preferences(conn)["bodies"], city_today(conn)
    return {"files": [_guess(name, read_name(name, bodies, today)) for name in body.names]}


def _guess(name: str, said: NameReading) -> dict:
    return {
        "name": name, "meeting_date": str(said.meeting_date or ""), "body": said.body, "file_kind": said.file_kind,
        "special": said.special, "notes": said.notes, "problem": said.problem,
    }


@router.post("/past-meetings/read-heading", response_model=PastFileGuessOut)
def read_past_file_heading(file: UploadFile = File(...), _: dict = Depends(get_staff_user)):
    """What the document itself says at its start, for a file whose name does not say enough. Nothing is saved."""
    require_not_demo_mode("Importing past meetings")
    raw = read_upload(file, AGENDA_ARCHIVE)
    name, _media_type = validate_doc(file.filename or "", raw)
    if not name.lower().endswith(".pdf"):
        raise Refusal("Only a PDF can be read here. Fill in the empty boxes yourself.")
    with pool.connection() as conn:
        bodies, today = load_preferences(conn)["bodies"], city_today(conn)
    # A scan is read for its first page alone, which takes seconds and not minutes.
    return _guess(name, read_heading(name, extract_pdf_text(raw) or _first_page(raw), bodies, today))


def _first_page(raw: bytes) -> str:
    return "".join(extract_pdf_document(raw, ocr_pages=[1])["pages_text"][:1])


def _read_file(file: UploadFile, kind: PastFileKind) -> tuple[bytes, str, str]:
    """The file, the name to keep it under, and its media type."""
    if (file.filename or "").lower().endswith(".doc"):
        raise Refusal(OLD_WORD_FILE)
    raw = read_upload(file, AGENDA_ARCHIVE)
    name, media_type = validate_doc(file.filename or "", raw)
    ext = os.path.splitext(name.lower())[1]
    if ext not in AGENDA_ARCHIVE.exts:
        raise Refusal(AGENDA_ARCHIVE.refusal)
    if ext != ".pdf" and kind == "packet":
        raise Refusal("The packet must be a PDF. Save the Word file as a PDF, or import it as an attachment.")
    return raw, name, media_type


def _minutes_as_pdf(raw: bytes, body: str) -> bytes:
    """Minutes that are a Word file, as a PDF that a screen reader can follow. The words stay, and the look changes."""
    title = f"{body} minutes"
    return html_to_pdf_bytes(f"<h1>{escape_html(title)}</h1>\n{render_docx_body_html(raw, heading_tag='h2')}", title=title, include_page_numbers=False)


def _check(conn: Conn, user: dict, kind: PastFileKind, raw: bytes, name: str, reason: str) -> dict | None:
    """The city's accessibility policy. An attachment is checked again before its agenda is published, and the others are not."""
    if kind != "attachment":
        return pdf_companions.enforce_pdf_upload_policy(conn, user, f"agenda_{kind}", 0, raw, filename=name, reason=reason)
    if name.lower().endswith(".pdf"):
        return pdf_companions.check_draft_pdf_upload(conn, raw, filename=name)
    return pdf_companions.enforce_document_upload_policy(conn, user, "agenda_document", 0, raw, filename=name, reason=reason)


def _agenda_for(conn: Conn, body: str, day: date, special: bool) -> Row | None:
    """The one agenda of this meeting, locked, if there is one."""
    found = [a for a in past_meeting_queries.lock_agendas_of_day(conn, body, day) if is_special(a["title"]) == special]
    if len(found) > 1:
        raise Conflict(f"{body} has {len(found)} agendas for {in_words(day)}. Open the right one and add the file there.")
    return found[0] if found else None


def _start_agenda(conn: Conn, user: dict, body: str, day: date, special: bool) -> Row:
    """A draft without a time of day, which nobody has given."""
    title = f"{'Special' if special else 'Regular'} Meeting"
    started = queries.insert_agenda(conn, {
        "title": title, "body": body, "meeting_date": day, "meeting_time": "",
        "status": first_category(load_preferences(conn)), "created_by": user["id"],
    }, past_meeting_queries.AGENDA_COLUMNS)
    log_agenda_event(conn, started["id"], "created", user["username"], "For the files of a past meeting")
    record_audit(user["username"], "agenda.created", "agendas", started["id"], f"Created agenda '{title}'", conn=conn)
    return started


def _require_private(conn: Conn, agenda: Row, kind: PastFileKind) -> None:
    """Refuse a file that residents would see at once, or as soon as the agenda publishes by itself."""
    if kind == "minutes" and agenda["minutes_status"] == "approved":
        raise Conflict("The minutes of this meeting are approved already. Open its agenda to change them.")
    if kind != "minutes" and (is_final(conn, agenda) or agenda["scheduled_publish_at"]):
        raise Conflict("The agenda of this meeting is published, or will be by itself. Open it to add the file there.")


def _attach(conn: Conn, agenda_id: int, user: dict, document: dict) -> int:
    """Put a file with the others of its meeting, in the order in which they come."""
    item_id = past_meeting_queries.item_called(conn, agenda_id, ATTACHED_TO) or queries.insert_item(
        conn, {"agenda_id": agenda_id, "position": past_meeting_queries.next_position(conn, agenda_id), "title": ATTACHED_TO},
    )
    return item_document_queries.insert_document(conn, {
        "agenda_item_id": item_id, "position": item_document_queries.next_document_position(conn, item_id),
        "title": document["filename"], "uploaded_by": user["id"], **document,
    })


@router.post("/past-meetings/files", response_model=PastFileImportedOut)
def import_past_file(
    file: UploadFile = File(...),
    meeting_date: TypedDay = Form(...),
    body: str = Form(..., max_length=500),
    file_kind: PastFileKind = Form(...),
    special: bool = Form(False),
    reason: str = Form("", max_length=500),
    user: dict = Depends(get_staff_user),
):
    """Add one file to the draft agenda of its meeting. ``reason`` is why an administrator takes files that fail the accessibility checks."""
    require_not_demo_mode("Importing past meetings")
    raw, name, media_type = _read_file(file, file_kind)
    digest = hashlib.sha256(raw).hexdigest()
    with pool.connection() as conn:
        require_configured_body(load_preferences(conn), body)
        today = city_today(conn)
        if meeting_date > today:
            raise field_error("This day has not come yet. Start an agenda for a coming meeting instead.", "meeting_date")
        if already := past_meeting_queries.agenda_with_import(conn, digest):
            return _already_there(already)
    from_word = file_kind == "minutes" and not name.lower().endswith(".pdf")
    if from_word:
        raw, name, media_type = _minutes_as_pdf(raw, body), f"{os.path.splitext(name)[0]}.pdf", "application/pdf"
    with pool.connection() as conn:
        check = _check(conn, user, file_kind, raw, name, reason)
    text = extract_pdf_text(raw) if file_kind != "attachment" else ""
    closed = looks_closed(name) or looks_closed(text[:HEADING])
    other_day = heading_day(text, today)
    differs = f"The file itself says {in_words(other_day)}. Check the date of this meeting." if other_day and other_day != meeting_date else ""

    # The key holds the digest, by which the same file is known when it is imported again.
    key = tenant_object_key(f"agendas/imported/{digest}-{uuid.uuid4().hex[:8]}{os.path.splitext(name.lower())[1]}")
    with (
        staged_object(document_storage(), document_bucket(), key, io.BytesIO(raw), length=len(raw), content_type=media_type),
        pool.connection() as conn, conn.transaction(),
    ):
        past_meeting_queries.wait_for_other_imports(conn)
        if already := past_meeting_queries.agenda_with_import(conn, digest):
            raise Conflict(f"This file was just imported to {already['title']}")
        agenda = _agenda_for(conn, body, meeting_date, special) or _start_agenda(conn, user, body, meeting_date, special)
        agenda_id = agenda["id"]
        _require_private(conn, agenda, file_kind)
        hides = file_kind == "packet" and past_meeting_queries.next_position(conn, agenda_id) > 1
        if file_kind == "attachment":
            hides = bool(agenda["uploaded_packet_key"])
            source, source_id = "agenda_document", _attach(conn, agenda_id, user, {
                "filename": name, "content_type": media_type, "size_bytes": len(raw), "sha256": digest, "object_key": key,
                "accessibility_ok": check["compliant"] if check and media_type == "application/pdf" else None,
            })
            touch_agenda(conn, agenda_id)
        else:
            if agenda[f"uploaded_{file_kind}_key"]:
                there = agenda[f"uploaded_{file_kind}_name"]
                raise Conflict(f"This meeting already has its {file_kind}: {there}. Nothing was replaced. Import this file as an attachment to keep both.")
            source, source_id = f"agenda_{file_kind}", agenda_id
            meeting_queries.save_uploaded_pdf(conn, agenda_id, file_kind, object_key=key, name=name, text=text)
            pdf_sizes.remember(conn, agenda_id, file_kind, len(raw))
            scan_queue.add(conn, agenda_id, file_kind, key)
        pdf_companions.record_override(conn, user, source, source_id, check)
        note = f"Imported '{file.filename if from_word else name}' as {'an attachment' if file_kind == 'attachment' else f'the {file_kind}'}"
        log_agenda_event(conn, agenda_id, "past_file_added", user["username"], ". ".join(filter(None, (note, LOOKS_CLOSED if closed else "", differs))))
        record_audit(user["username"], "agenda.past_file_added", "agendas", agenda_id, note, conn=conn)
    notes = [*([_FROM_WORD] if from_word else []), *([LOOKS_CLOSED] if closed else []), *([differs] if differs else []), *([_HIDES] if hides else [])]
    return {"agenda_id": agenda_id, "agenda_title": agenda["title"], "added": True, "notes": notes}


def _already_there(agenda: Row) -> dict:
    return {"agenda_id": agenda["id"], "agenda_title": agenda["title"], "added": False, "notes": []}
