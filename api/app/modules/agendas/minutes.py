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

"""Drafting minutes and sending them for approval."""
from datetime import date
import hashlib
import io
import re
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.sessions import db_user_id
from ...auth.config import require_not_demo_mode
from ...values.dates import long_date, saved_date
from ...db import pool
from ...storage import document_bucket, document_storage, staged_object
from ...tenancy import tenant_object_key
from ...db.rows import returned_row
from .agenda_pdf.packet_and_minutes import MINUTES_DRAFT_END
from .finality import require_agenda_not_finalized, require_minutes_editable
from .helpers import load_agenda, load_preferences, next_item_position, get_staff_user
from .member_names import with_public_names
from .schema import _SAFE_NAME_RE
from .scheduled import require_ready_if_scheduled
from .packets import get_or_render_minutes_bytes
from .staff_answers import AgendaDetailOut, MinutesForApprovalOut

router = APIRouter()


_GENERATED_DRAFT_RE = re.compile(
    r"^DRAFT MINUTES — (?:(?!^DRAFT MINUTES — ).)*?^" + re.escape(MINUTES_DRAFT_END) + r"[ \t]*$",
    re.MULTILINE | re.DOTALL,
)


def _is_in_title(day: date, title: str) -> bool:
    """Whether staff typed the date in the title: as stored, as shown on the site, or as "January 5, 2027"."""
    return any(written in title for written in (str(day), long_date(day), f"{day:%B} {day.day}, {day.year}"))


def _date_for(agenda: dict) -> str:
    """The date to put after a meeting's title, unless the title already gives it."""
    day = saved_date(str(agenda.get("meeting_date") or ""))
    if not day or _is_in_title(day, agenda["title"]):
        return ""
    return f" ({long_date(day)})"


def _notes_outside_draft(notes: str) -> str:
    """Return the meeting notes without a previously generated draft, keeping everything typed by staff."""
    kept = [part.strip() for part in _GENERATED_DRAFT_RE.split(notes or "")]
    return "\n".join(part for part in kept if part)


def _attendance_from_roll_calls(items: list[dict]) -> str:
    """Who the roll calls show as there, and as away: present means present for at least one vote."""
    present: dict[str, None] = {}
    absent: dict[str, None] = {}
    for item in items:
        for entry in item.get("minutes_roll_call") or []:
            member, vote = str(entry.get("member") or "").strip(), entry.get("vote")
            if member and vote:
                (absent if vote == "absent" else present)[member] = None
    lines = (("Present", list(present)), ("Absent", [m for m in absent if m not in present]))
    return "\n".join(f"{label}: {', '.join(names)}" for label, names in lines if names)


@router.post("/{agenda_id}/generate-minutes-draft", response_model=AgendaDetailOut, response_model_exclude_unset=True)
def generate_minutes_draft(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Make the minutes a draft, ready to read.

    The minutes print every item from its own record, so nothing about the items is copied into the notes.
    Attendance is filled in from the roll calls if nobody has typed it, and a text draft that an earlier
    version wrote into the notes is taken out.
    """
    with pool.connection() as conn, conn.transaction():
        # Lock first so a concurrent approval is seen rather than undone.
        conn.execute("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
        ag = load_agenda(conn, agenda_id)
        if not ag:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if ag.get("minutes_status") == "approved":
            raise HTTPException(status_code=409, detail="Approved minutes cannot be overwritten with an auto-generated draft")
        attendance = ag.get("minutes_attendance") or _attendance_from_roll_calls(
            with_public_names(conn, ag.get("items") or [])
        )
        conn.execute(
            "UPDATE agendas SET minutes_notes = %s, minutes_attendance = %s, minutes_status = 'draft', "
            "updated_at = now() WHERE id = %s",
            (_notes_outside_draft(ag.get("minutes_notes") or ""), attendance, agenda_id),
        )
        updated = load_agenda(conn, agenda_id)
        record_audit(user["username"], "agenda.generate_minutes_draft", "agendas", agenda_id, "Prepared draft minutes", conn=conn)
    return updated


class SendMinutesForApprovalIn(BaseModel):
    target_agenda_id: int
    section: str = Field(default="Consent Agenda", max_length=120)
    title: str = Field(default="", max_length=300)
    recommended_motion: str = Field(default="", max_length=2000)


@router.post(
    "/{agenda_id}/minutes/send-for-approval", status_code=201,
    response_model=MinutesForApprovalOut, response_model_exclude_unset=True,
)
def send_minutes_for_approval(
    agenda_id: int,
    body: SendMinutesForApprovalIn,
    user: dict = Depends(get_staff_user),
):
    """Create an agenda item on a subsequent agenda with this meeting's minutes PDF attached for approval."""
    require_not_demo_mode("Sending minutes for approval")
    if body.target_agenda_id == agenda_id:
        raise HTTPException(status_code=400, detail="Select a different agenda to receive the minutes item.")

    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
        if not agenda:
            raise HTTPException(status_code=404, detail="Source agenda not found")
        target = load_agenda(conn, body.target_agenda_id)
        if not target:
            raise HTTPException(status_code=404, detail="Target agenda not found")
        require_agenda_not_finalized(conn, body.target_agenda_id, not_found_detail="Target agenda not found")
        require_minutes_editable(conn, body.target_agenda_id, user)
        prefs = load_preferences(conn)

    pdf_bytes = get_or_render_minutes_bytes(agenda, prefs)
    date_part = _date_for(agenda)
    item_title = body.title.strip() or f"Approve Minutes — {agenda['title']}{date_part}"
    rec_motion = (
        body.recommended_motion.strip()
        or f"Approve the minutes of {agenda['title']}{date_part} as presented."
    )
    section_name = body.section.strip() or "Consent Agenda"
    safe_base = _SAFE_NAME_RE.sub("_", agenda["title"] or "minutes")[:48].strip("_") or "minutes"
    filename = f"{safe_base}_minutes.pdf"
    doc_title = f"Draft Minutes — {agenda['title']}{date_part}"
    digest = hashlib.sha256(pdf_bytes).hexdigest()

    obj_key = tenant_object_key(f"agendas/{body.target_agenda_id}/minutes/{uuid.uuid4().hex[:8]}_{filename}")
    with (
        staged_object(
            document_storage(),
            document_bucket(),
            obj_key,
            io.BytesIO(pdf_bytes),
            length=len(pdf_bytes),
            content_type="application/pdf",
        ),
        pool.connection() as conn,
        conn.transaction(),
    ):
        require_agenda_not_finalized(conn, body.target_agenda_id, not_found_detail="Target agenda not found")
        require_minutes_editable(conn, body.target_agenda_id, user)
        next_pos = next_item_position(conn, body.target_agenda_id, section_name, item_title)
        item_row = returned_row(conn.execute(
            "INSERT INTO agenda_items "
            "(agenda_id, position, title, description, section, recommended_motion, source_agenda_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                body.target_agenda_id,
                next_pos,
                item_title,
                f"Proposed meeting minutes from {agenda['title']}{date_part} submitted for approval.",
                section_name,
                rec_motion,
                agenda_id,
            ),
        ))
        new_item_id = item_row["id"]
        conn.execute(
            "INSERT INTO agenda_documents "
            "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
            "VALUES (%s, 1, %s, %s, 'application/pdf', %s, %s, %s, %s)",
            (new_item_id, doc_title, filename, len(pdf_bytes), digest, obj_key, db_user_id(user)),
        )
        require_ready_if_scheduled(conn, body.target_agenda_id, user, [new_item_id])
        conn.execute("UPDATE agendas SET updated_at = now() WHERE id = %s", (body.target_agenda_id,))

        record_audit(
            user["username"],
            "agenda.send_minutes_for_approval",
            "agendas",
            body.target_agenda_id,
            f"Added minutes of agenda #{agenda_id} to agenda #{body.target_agenda_id} (item #{new_item_id})",
            conn=conn,
        )
    return {
        "ok": True,
        "target_agenda_id": body.target_agenda_id,
        "target_agenda_title": target["title"],
        "item_id": new_item_id,
        "item_title": item_title,
    }
