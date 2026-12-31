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

"""Where an agenda item goes once it has passed: into the City Code, or into Public Records."""
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...values.dates import day_text, parse_optional_date
from ...db import pool
from ...registry.offers import AdoptedText, ArchivedFile, ArchivedRecord, CodeAdoption, RecordsArchive
from ...db.rows import Conn, Row
from ...storage import document_bucket, document_storage, remove_storage_objects
from ...tenancy import tenant_object_key
from ... import registry
from .finality import is_council_finalized
from .helpers import get_staff_user, log_agenda_event, touch_agenda
from .models import AdoptToCodeIn
from .schema import CopySource, _SAFE_NAME_RE
from ...text.words import counted
from .staff_answers import AdoptedToCodeOut, FiledInRecordsOut


router = APIRouter()


_NOT_PASSED_RE = re.compile(
    r"^\s*(failed|defeated|denied|rejected|tabled|postponed|continued|deferred|referred|withdrawn|"
    r"no action|informational|(motion )?(not|did not) )",
    re.IGNORECASE,
)
_PASSED_RE = re.compile(r"^\s*((motion|ordinance|resolution)\s+)?(passed|approved|adopted|carried)\b", re.IGNORECASE)
_TALLY_RE = re.compile(r"\s*(\d+)\s*[-–]\s*(\d+)")
OUTCOME_FAILED = "The recorded outcome shows this item did not pass. Correct the minutes before adopting it."
OUTCOME_UNRECORDED = (
    "No passing vote is recorded for this item. Record the vote in the Live Clerk Console or in "
    "Full Minutes & PDF, then adopt it."
)


def _why_not_adopted(minutes_action: str | None, roll_call: list | None, minutes_vote: str | None) -> str:
    """Why the minutes do not allow adoption, or "". The clerk's action text wins over the votes."""
    action = minutes_action or ""
    if _NOT_PASSED_RE.match(action):
        return OUTCOME_FAILED
    if _PASSED_RE.match(action):
        return ""
    votes = [str(e.get("vote") or "").lower() for e in (roll_call or []) if isinstance(e, dict)]
    ayes, nays = votes.count("aye"), votes.count("nay")
    if not ayes + nays and (tally := _TALLY_RE.match(minutes_vote or "")):
        ayes, nays = int(tally[1]), int(tally[2])
    if ayes > nays:
        return ""
    return OUTCOME_FAILED if ayes + nays else OUTCOME_UNRECORDED


def _code_adoption_for(user: dict) -> CodeAdoption:
    if not has_permission(user, "codification.manage"):
        raise HTTPException(status_code=403, detail=registry.needs_permission("codification.manage"))
    city_code = registry.find_offer(CodeAdoption)
    if not city_code:
        raise HTTPException(status_code=404, detail='Module "codification" is disabled')
    return city_code


def _lock_passed_item(conn: Conn, agenda_id: int, item_id: int) -> Row:
    """The item and its meeting, locked, if the minutes record that it passed."""
    row = conn.execute(
        "SELECT i.title, i.ordinance_number, a.meeting_date, a.minutes_status, "
        "       i.minutes_action, i.minutes_roll_call, i.minutes_vote "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.id = %s AND i.agenda_id = %s FOR UPDATE OF a, i",
        (item_id, agenda_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Agenda item not found")
    if why := _why_not_adopted(row["minutes_action"], row["minutes_roll_call"], row["minutes_vote"]):
        raise HTTPException(status_code=409, detail=why)
    return row


@router.post(
    "/{agenda_id}/items/{item_id}/adopt-to-code",
    response_model=AdoptedToCodeOut, response_model_exclude_unset=True,
)
def adopt_ordinance_to_code(
    agenda_id: int,
    item_id: int,
    body: AdoptToCodeIn,
    user: dict = Depends(get_staff_user),
):
    """Adopt an ordinance agenda item and tag/update the corresponding City Code section."""
    require_not_demo_mode("Adopting ordinance to City Code")
    city_code = _code_adoption_for(user)
    sec_num = body.section_number

    with pool.connection() as conn:
        row = _lock_passed_item(conn, agenda_id, item_id)
        ord_num = body.ordinance_number.strip() or (row["ordinance_number"] or "").strip()
        if not ord_num:
            raise HTTPException(status_code=400, detail="ordinance_number is required to tag City Code")

        eff_date = parse_optional_date(body.effective_date, field="effective_date") or row["meeting_date"]
        sec_id, action = city_code.adopt(
            conn,
            AdoptedText(
                chapter_id=body.chapter_id,
                section_number=sec_num,
                title=body.section_title.strip(),
                new_title=(row["title"] or "").strip(),
                body=body.body.strip(),
                ordinance_number=ord_num,
                effective_date=eff_date,
                change_summary=body.change_summary.strip() or f"Adopted via {ord_num}",
                is_published=body.is_published if "is_published" in body.model_fields_set else None,
                publish_new=body.is_published,
            ),
            edited_by=user["username"],
        )

        # Approved minutes are the official record, so codifying must not change them.
        if row["minutes_status"] != "approved":
            conn.execute(
                "UPDATE agenda_items SET ordinance_number = %s, "
                "minutes_action = COALESCE(NULLIF(minutes_action, ''), 'Adopted') "
                "WHERE id = %s AND agenda_id = %s",
                (ord_num, item_id, agenda_id),
            )
        log_agenda_event(
            conn,
            agenda_id,
            "item_adopted_to_code",
            user["username"],
            f"Adopted {ord_num} to City Code § {sec_num}",
        )
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"],
            "agenda.adopted_to_code",
            "agendas",
            str(agenda_id),
            f"Adopted item #{item_id} ({ord_num}) to City Code § {sec_num}",
            conn=conn,
        )
    return {
        "status": "codified",
        "action": action,
        "section_id": sec_id,
        "chapter_id": body.chapter_id,
        "section_number": sec_num,
        "ordinance_ref": ord_num,
        "effective_date": day_text(eff_date),
    }


class ArchiveToRecordsIn(BaseModel):
    doc_number: str = Field(default="", max_length=500)
    category: str = Field(default="Resolution", max_length=120)
    title: str = Field(default="", max_length=500)
    counterparty: str = Field(default="", max_length=500)
    effective_date: str = Field(default="", max_length=64)
    expiration_date: str = Field(default="", max_length=64)
    is_public: bool | None = None  # left out: public once the agenda is finalized
    notes: str = Field(default="", max_length=20000)


def _archive_numbered(conn: Conn, records: RecordsArchive, record: ArchivedRecord, username: str) -> tuple[int, str]:
    """Archive under the record's own number, or the next one when it has none. Returns the ID and the number."""
    if record.doc_number:
        return records.archive(conn, record, created_by=username), record.doc_number
    return records.archive_with_number(conn, record, created_by=username)


@router.post(
    "/{agenda_id}/items/{item_id}/archive-to-records", status_code=201,
    response_model=FiledInRecordsOut, response_model_exclude_unset=True,
)
def archive_agenda_item_to_records(
    agenda_id: int,
    item_id: int,
    body: ArchiveToRecordsIn,
    user: dict = Depends(get_staff_user),
):
    """Archive an agenda item (contract, resolution, etc.) and its attached files into Public Records."""
    require_not_demo_mode("Archiving agenda item to records")
    if not has_permission(user, "records.manage"):
        raise HTTPException(status_code=403, detail=registry.needs_permission("records.manage"))
    records = registry.find_offer(RecordsArchive)
    if not records:
        raise HTTPException(status_code=404, detail='Module "records" is disabled')

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT i.title, i.description, i.ordinance_number, a.meeting_date "
            "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.id = %s AND i.agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")
        finalized = is_council_finalized(conn, agenda_id)
        is_public = finalized if body.is_public is None else body.is_public
        if is_public and not finalized:
            raise HTTPException(
                status_code=409,
                detail="Items on a draft agenda cannot be published. Publish the agenda first, or archive the item without publishing it.",
            )
        doc_rows = conn.execute(
            "SELECT id, title, filename, content_type, size_bytes, sha256, object_key "
            "FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
            (item_id,),
        ).fetchall()

    item_title, item_desc = row["title"], row["description"]
    item_ord_num, meeting_date = row["ordinance_number"], row["meeting_date"]
    rec_title = body.title.strip() or item_title
    rec_cat = body.category.strip() or "Resolution"
    rec_doc_num = body.doc_number.strip() or (item_ord_num or "").strip()
    eff_date = parse_optional_date(body.effective_date, field="effective_date") or meeting_date
    notes = body.notes.strip() or (item_desc or "").strip()

    bucket = document_bucket()
    storage = document_storage()
    copied_files: list[ArchivedFile] = []
    copied_keys: list[str] = []
    try:
        for d in doc_rows:
            d_title, fname, ctype = d["title"], d["filename"], d["content_type"]
            sz, sha, src_key = d["size_bytes"], d["sha256"], d["object_key"]
            safe_name = _SAFE_NAME_RE.sub("_", fname or "document").strip("._") or "document"
            dest_key = tenant_object_key(f"records/agenda_{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
            file_ctype = ctype or "application/octet-stream"
            try:
                storage.copy_object(bucket, dest_key, CopySource(bucket, src_key))
            except Exception as exc:
                raise HTTPException(status_code=404, detail="Document file not found in storage") from exc
            copied_keys.append(dest_key)
            copied_files.append(ArchivedFile(
                title=d_title or fname,
                filename=fname,
                content_type=file_ctype,
                size_bytes=int(sz or 0),
                sha256=sha or "",
                object_key=dest_key,
            ))

        copied = len(copied_files)
        with pool.connection() as conn:
            rec_id, rec_doc_num = _archive_numbered(conn, records, ArchivedRecord(
                doc_number=rec_doc_num,
                category=rec_cat,
                title=rec_title,
                counterparty=body.counterparty.strip(),
                effective_date=eff_date,
                expiration_date=parse_optional_date(body.expiration_date, field="expiration_date"),
                notes=notes,
                is_public=is_public,
                files=copied_files,
            ), user["username"])

            log_agenda_event(
                conn,
                agenda_id,
                "item_archived_to_records",
                user["username"],
                f"Archived '{rec_title}' to Public Records ({rec_cat}, {counted(copied, 'file')})",
            )
            touch_agenda(conn, agenda_id)
            record_audit(user["username"], "agenda.archived_to_records", "agendas", agenda_id, f"Archived item #{item_id} to record #{rec_id} ({copied} files)", conn=conn)
    except BaseException:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise

    return {
        "record_id": rec_id,
        "doc_number": rec_doc_num,
        "category": rec_cat,
        "title": rec_title,
        "copied_files": copied,
    }
