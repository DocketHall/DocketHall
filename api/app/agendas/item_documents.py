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
"""Agendas sub-router module."""
from contextlib import ExitStack
import hashlib
import io
import logging
import os
import re
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ..agenda_pdf import render_legislative_document_pdf, render_single_document_pdf
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..storage import safe_inline_media_type, staged_object
from ..tenancy import tenant_object_key
from .helpers import (
    load_agenda,
    load_preferences,
    log_agenda_event,
    renumber_docs,
    require_agenda_not_finalized,
    touch_agenda,
    validate_doc,
    get_staff_user,
)
from .models import (
    AdoptToCodeIn,
    DocPatch,
    GenerateDocIn,
    TextDocIn,
)
from .schema import (
    CopySource,
    MAX_DOC_BYTES,
    _SAFE_NAME_RE,
    document_bucket,
    read_upload_limited,
    remove_storage_objects,
    document_storage,
)
from .. import registry, storage as storage_mod
from ..rows import returned_row

router = APIRouter()
logger = logging.getLogger(__name__)



@router.post("/{agenda_id}/items/{item_id}/documents", status_code=201)
async def upload_document(
    agenda_id: int,
    item_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    override_reason: str = Form("", max_length=500),
    alt_text: str = Form("", max_length=2000),
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Uploading agenda documents")
    data = await read_upload_limited(file, MAX_DOC_BYTES, "100 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    safe_name, content_type = validate_doc(file.filename or "", data)
    doc_title = title.strip() or safe_name
    digest = hashlib.sha256(data).hexdigest()

    def _store_document() -> dict:
        with pool.connection() as conn:
            require_agenda_not_finalized(conn, agenda_id)
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (item_id, agenda_id),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Agenda item not found")
            if content_type == "application/pdf":
                # Imported here: at the top it loops through a package __init__.
                from ..pdf.companions import enforce_pdf_upload_policy
                enforce_pdf_upload_policy(
                    conn,
                    user,
                    "agenda_document",
                    0,
                    data,
                    filename=safe_name,
                    override_reason=override_reason,
                )

        object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with staged_object(  # noqa: SIM117
            document_storage(),
            document_bucket(),
            object_key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        ):
            with pool.connection() as conn, conn.transaction():
                require_agenda_not_finalized(conn, agenda_id)
                if not conn.execute(
                    "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
                    (item_id, agenda_id),
                ).fetchone():
                    raise HTTPException(status_code=404, detail="Agenda item not found")
                next_pos = returned_row(conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                    (item_id,),
                ))[0]
                conn.execute(
                    "INSERT INTO agenda_documents "
                    "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, "
                    "uploaded_by, alt_text) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        item_id,
                        next_pos,
                        doc_title,
                        safe_name,
                        content_type,
                        len(data),
                        digest,
                        object_key,
                        user["id"],
                        alt_text.strip() if isinstance(alt_text, str) else "",
                    ),
                )
                touch_agenda(conn, agenda_id)
                loaded = load_agenda(conn, agenda_id)
                if loaded is None:
                    raise HTTPException(status_code=404, detail="Agenda not found")
                return loaded

    return await run_in_threadpool(_store_document)


@router.post("/{agenda_id}/items/{item_id}/text-documents", status_code=201)
def create_text_document(
    agenda_id: int,
    item_id: int,
    body: TextDocIn,
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Creating agenda text documents")
    doc_title = body.title.strip()
    text = body.content.strip()
    if not doc_title:
        raise HTTPException(status_code=400, detail="Document title is required")
    if not text:
        raise HTTPException(status_code=400, detail="Document text is required")

    data = text.encode("utf-8")
    slug = _SAFE_NAME_RE.sub("_", doc_title).strip("._") or "note"
    safe_name = f"{slug[:60]}.txt"
    digest = hashlib.sha256(data).hexdigest()

    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        if not conn.execute(
            "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone():
            raise HTTPException(status_code=404, detail="Agenda item not found")

    object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    with staged_object(  # noqa: SIM117
        document_storage(),
        document_bucket(),
        object_key,
        io.BytesIO(data),
        length=len(data),
        content_type="text/plain; charset=utf-8",
    ):
        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, agenda_id)
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
                (item_id, agenda_id),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Agenda item not found")
            next_pos = returned_row(conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ))[0]
            conn.execute(
                "INSERT INTO agenda_documents "
                "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    item_id,
                    next_pos,
                    doc_title,
                    safe_name,
                    "text/plain; charset=utf-8",
                    len(data),
                    digest,
                    object_key,
                    user["id"],
                ),
            )
            touch_agenda(conn, agenda_id)
            return load_agenda(conn, agenda_id)


@router.post("/{agenda_id}/items/{item_id}/generate-document", status_code=201)
def generate_document_from_template(
    agenda_id: int,
    item_id: int,
    body: GenerateDocIn,
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Generating agenda documents")
    doc_title = body.title.strip()
    raw_body = body.body.strip()
    if not doc_title or not raw_body:
        raise HTTPException(status_code=400, detail="Document title and body are required")

    doc_num = body.doc_number.strip()
    eff_date = body.effective_date.strip()

    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        ag_row = conn.execute(
            "SELECT meeting_date FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not ag_row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        if not conn.execute(
            "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s",
            (item_id, agenda_id),
        ).fetchone():
            raise HTTPException(status_code=404, detail="Agenda item not found")

        prefs = load_preferences(conn)

    city_name = (prefs.get("city_name") or prefs.get("city_title") or "Municipality").strip()
    meeting_date_str = str(ag_row["meeting_date"]) if ag_row["meeting_date"] else ""
    rendered_body = (
        raw_body
        .replace("{{city_name}}", city_name)
        .replace("{{doc_number}}", doc_num or "TBD")
        .replace("{{title}}", doc_title)
        .replace("{{meeting_date}}", meeting_date_str or "TBD")
        .replace("{{effective_date}}", eff_date or meeting_date_str or "upon adoption")
    )

    pdf_bytes = render_legislative_document_pdf(
        city_name=city_name,
        doc_kind=body.doc_kind,
        doc_number=doc_num,
        title=doc_title,
        body=rendered_body,
        meeting_date=meeting_date_str,
        effective_date=eff_date,
        signatory_primary=body.signatory_primary,
        signatory_secondary=body.signatory_secondary,
    )

    label = f"{doc_num} — {doc_title}" if doc_num else doc_title
    slug = _SAFE_NAME_RE.sub("_", doc_num or doc_title).strip("._") or "document"
    safe_name = f"{slug[:60]}.pdf"
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    with staged_object(  # noqa: SIM117
        document_storage(),
        document_bucket(),
        object_key,
        io.BytesIO(pdf_bytes),
        length=len(pdf_bytes),
        content_type="application/pdf",
    ):
        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, agenda_id)
            if not conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
                (item_id, agenda_id),
            ).fetchone():
                raise HTTPException(status_code=404, detail="Agenda item not found")
            next_pos = returned_row(conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                (item_id,),
            ))[0]
            conn.execute(
                "INSERT INTO agenda_documents "
                "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    item_id,
                    next_pos,
                    label,
                    safe_name,
                    "application/pdf",
                    len(pdf_bytes),
                    digest,
                    object_key,
                    user["id"],
                ),
            )
            if doc_num:
                conn.execute(
                    "UPDATE agenda_items SET ordinance_number = %s WHERE id = %s AND agenda_id = %s",
                    (doc_num, item_id, agenda_id),
                )
            touch_agenda(conn, agenda_id)
            return load_agenda(conn, agenda_id)


_NOT_PASSED_RE = re.compile(
    r"^\s*(failed|defeated|denied|rejected|tabled|postponed|continued|deferred|referred|withdrawn|"
    r"no action|informational|(motion )?(not|did not) )",
    re.IGNORECASE,
)


def _item_did_not_pass(minutes_action: str | None, roll_call: list | None) -> bool:
    """Return True if the recorded outcome contradicts adoption. The clerk's action text wins over the tally."""
    if minutes_action and minutes_action.strip():
        return bool(_NOT_PASSED_RE.match(minutes_action))
    votes = [str(e.get("vote") or "").lower() for e in (roll_call or []) if isinstance(e, dict)]
    ayes, nays = votes.count("aye"), votes.count("nay")
    return ayes + nays > 0 and ayes <= nays


@router.post("/{agenda_id}/items/{item_id}/adopt-to-code")
def adopt_ordinance_to_code(  # noqa: C901
    agenda_id: int,
    item_id: int,
    body: AdoptToCodeIn,
    user: dict = Depends(get_staff_user),
):
    """Adopt an ordinance agenda item and tag/update the corresponding City Code section."""
    require_not_demo_mode("Adopting ordinance to City Code")
    if not has_permission(user, "codification.manage"):
        raise HTTPException(status_code=403, detail="Insufficient permissions: codification.manage required")
    if not registry.is_module_enabled("codification"):
        raise HTTPException(status_code=404, detail='Module "codification" is disabled')
    sec_num = body.section_number.strip()
    if not sec_num:
        raise HTTPException(status_code=400, detail="section_number is required")

    with pool.connection() as conn:
        row = conn.execute(
            "SELECT i.title, i.ordinance_number, a.meeting_date, a.minutes_status, "
            "       i.minutes_action, i.minutes_roll_call "
            "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.id = %s AND i.agenda_id = %s FOR UPDATE OF a, i",
            (item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda item not found")

        item_title, item_ord_num = row["title"], row["ordinance_number"]
        meeting_date, minutes_status = row["meeting_date"], row["minutes_status"]
        minutes_action, roll_call = row["minutes_action"], row["minutes_roll_call"]
        if _item_did_not_pass(minutes_action, roll_call):
            raise HTTPException(
                status_code=409,
                detail="The recorded outcome shows this item did not pass. Correct the minutes before adopting it.",
            )
        ord_num = body.ordinance_number.strip() or (item_ord_num or "").strip()
        if not ord_num:
            raise HTTPException(status_code=400, detail="ordinance_number is required to tag City Code")

        eff_date = body.effective_date.strip() or (str(meeting_date) if meeting_date else "")
        sec_title = body.section_title.strip()
        sec_body = body.body.strip()
        summary = body.change_summary.strip() or f"Adopted via {ord_num}"

        chap = conn.execute("SELECT id FROM code_chapters WHERE id = %s", (body.chapter_id,)).fetchone()
        if not chap:
            raise HTTPException(status_code=404, detail="Code chapter not found")

        existing = conn.execute(
            "SELECT id, body, is_published FROM code_sections WHERE chapter_id = %s AND section_number = %s",
            (body.chapter_id, sec_num),
        ).fetchone()
        if existing:
            sec_id, prev_body, prev_published = existing["id"], existing["body"], existing["is_published"]
            new_body = sec_body or prev_body
            published = body.is_published if "is_published" in body.model_fields_set else prev_published
            conn.execute(
                "UPDATE code_sections SET title = COALESCE(NULLIF(%s, ''), title), "
                "body = %s, ordinance_ref = %s, effective_date = %s, is_published = %s, updated_at = now() "
                "WHERE id = %s",
                (sec_title, new_body, ord_num, eff_date, published, sec_id),
            )
            conn.execute(
                "INSERT INTO code_revisions "
                "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (sec_id, ord_num, eff_date, summary, prev_body, new_body, user["username"]),
            )
            action = "updated"
        else:
            if not sec_body:
                raise HTTPException(status_code=400, detail="Enter the adopted code text for a new section")
            sec_title = sec_title or (item_title or "").strip()
            inserted = returned_row(conn.execute(
                "INSERT INTO code_sections "
                "(chapter_id, node_type, section_number, title, body, ordinance_ref, effective_date, is_published) "
                "VALUES (%s, 'section', %s, %s, %s, %s, %s, %s) RETURNING id",
                (body.chapter_id, sec_num, sec_title, sec_body, ord_num, eff_date, body.is_published),
            ))
            sec_id = inserted["id"]
            conn.execute(
                "INSERT INTO code_revisions "
                "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, '', %s, %s)",
                (sec_id, ord_num, eff_date, summary, sec_body, user["username"]),
            )
            action = "created"

        # Approved minutes are the official record, so codifying must not change them.
        if minutes_status != "approved":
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
    )
    return {
            "status": "codified",
            "action": action,
            "section_id": sec_id,
            "chapter_id": body.chapter_id,
            "section_number": sec_num,
            "ordinance_ref": ord_num,
            "effective_date": eff_date,
        }


class ArchiveToRecordsIn(BaseModel):
    doc_number: str = Field(default="", max_length=500)
    category: str = Field(default="Resolution", max_length=120)
    title: str = Field(default="", max_length=500)
    counterparty: str = Field(default="", max_length=500)
    effective_date: str = Field(default="", max_length=64)
    expiration_date: str = Field(default="", max_length=64)
    is_public: bool = True
    notes: str = Field(default="", max_length=20000)


@router.post("/{agenda_id}/items/{item_id}/archive-to-records", status_code=201)
def archive_agenda_item_to_records(
    agenda_id: int,
    item_id: int,
    body: ArchiveToRecordsIn,
    user: dict = Depends(get_staff_user),
):
    """Archive an agenda item (contract, resolution, etc.) and its attached files into Public Records."""
    require_not_demo_mode("Archiving agenda item to records")
    if not has_permission(user, "records.manage"):
        raise HTTPException(status_code=403, detail="Insufficient permissions: records.manage required")
    if not registry.is_module_enabled("records"):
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
    eff_date = body.effective_date.strip() or (meeting_date.isoformat() if meeting_date else "")
    notes = body.notes.strip() or (item_desc or "").strip()

    bucket = document_bucket()
    storage = document_storage()
    copied_files: list[tuple[str, str, str, int, str, str]] = []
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
            copied_files.append((
                d_title or fname,
                fname,
                file_ctype,
                int(sz or 0),
                sha or "",
                dest_key,
            ))

        copied = len(copied_files)
        with pool.connection() as conn:
            rec = returned_row(conn.execute(
                "INSERT INTO repository_documents "
                "(doc_number, category, title, counterparty, effective_date, expiration_date, "
                " status, notes, is_public, created_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'active', %s, %s, %s) RETURNING id",
                (
                    rec_doc_num,
                    rec_cat,
                    rec_title,
                    body.counterparty.strip(),
                    eff_date,
                    body.expiration_date.strip(),
                    notes,
                    body.is_public,
                    user["username"],
                ),
            ))
            rec_id = rec["id"]

            for d_title, fname, file_ctype, size_bytes, file_sha, dest_key in copied_files:
                conn.execute(
                    "INSERT INTO repository_files "
                    "(document_id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (rec_id, d_title, fname, file_ctype, size_bytes, file_sha, dest_key, user["username"]),
                )

            log_agenda_event(
                conn,
                agenda_id,
                "item_archived_to_records",
                user["username"],
                f"Archived '{rec_title}' to Public Records ({rec_cat}, {copied} file(s))",
            )
            touch_agenda(conn, agenda_id)
    except BaseException:
        if copied_keys:
            remove_storage_objects(copied_keys)
        raise

    record_audit(user["username"], "agenda.archived_to_records", "agendas", agenda_id, f"Archived item #{item_id} to record #{rec_id} ({copied} files)")
    return {
        "record_id": rec_id,
        "doc_number": rec_doc_num,
        "category": rec_cat,
        "title": rec_title,
        "copied_files": copied,
    }


@router.patch("/{agenda_id}/items/{item_id}/documents/{doc_id}")
def update_document(  # noqa: C901, PLR0912, PLR0915
    agenda_id: int,
    item_id: int,
    doc_id: int,
    body: DocPatch,
    _: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Updating agenda documents")
    new_key: str | None = None
    old_key: str | None = None
    new_data: bytes | None = None
    new_digest: str | None = None

    with ExitStack() as stack:
        if body.content is not None:
            with pool.connection() as conn:
                require_agenda_not_finalized(conn, agenda_id)
                cur = conn.execute(
                    "SELECT d.id, d.filename, d.object_key, d.content_type FROM agenda_documents d "
                    "JOIN agenda_items i ON i.id = d.agenda_item_id "
                    "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s",
                    (doc_id, item_id, agenda_id),
                ).fetchone()
                if not cur:
                    raise HTTPException(status_code=404, detail="Document not found")
                fname = cur["filename"] or ""
                fname_l = fname.lower()
                if not (fname_l.endswith(".txt") or fname_l.endswith(".md") or fname_l.endswith(".csv")):
                    raise HTTPException(status_code=400, detail="Only text attachments can be edited inline")
                ctype = cur["content_type"] or "text/plain; charset=utf-8"

            new_data = body.content.encode("utf-8")
            new_digest = hashlib.sha256(new_data).hexdigest()
            safe_name = _SAFE_NAME_RE.sub("_", fname or "document.txt").strip("._") or "document.txt"
            new_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
            stack.enter_context(
                staged_object(
                    document_storage(),
                    document_bucket(),
                    new_key,
                    io.BytesIO(new_data),
                    length=len(new_data),
                    content_type=ctype,
                )
            )

        with pool.connection() as conn, conn.transaction():
            require_agenda_not_finalized(conn, agenda_id)
            conn.execute(
                "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
                (item_id, agenda_id),
            ).fetchone()
            cur = conn.execute(
                "SELECT d.id, d.position, d.filename, d.object_key, d.content_type FROM agenda_documents d "
                "JOIN agenda_items i ON i.id = d.agenda_item_id "
                "WHERE d.id = %s AND i.id = %s AND i.agenda_id = %s FOR UPDATE OF d",
                (doc_id, item_id, agenda_id),
            ).fetchone()
            if not cur:
                raise HTTPException(status_code=404, detail="Document not found")
            old_key = cur["object_key"]

            dest_item_id = item_id
            if body.target_item_id is not None and body.target_item_id != item_id:
                if not conn.execute(
                    "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
                    (body.target_item_id, agenda_id),
                ).fetchone():
                    raise HTTPException(status_code=404, detail="Target agenda item not found")
                dest_item_id = body.target_item_id

            if body.title is not None:
                new_title = body.title.strip()
                if not new_title:
                    raise HTTPException(status_code=400, detail="Document title cannot be empty")
                conn.execute(
                    "UPDATE agenda_documents SET title = %s WHERE id = %s",
                    (new_title, doc_id),
                )

            if body.alt_text is not None:
                conn.execute(
                    "UPDATE agenda_documents SET alt_text = %s WHERE id = %s",
                    (body.alt_text.strip(), doc_id),
                )

            if new_key is not None and new_data is not None and new_digest is not None:
                fname_l = (cur["filename"] or "").lower()
                if not (fname_l.endswith(".txt") or fname_l.endswith(".md") or fname_l.endswith(".csv")):
                    raise HTTPException(status_code=400, detail="Only text attachments can be edited inline")
                conn.execute(
                    "UPDATE agenda_documents SET object_key = %s, size_bytes = %s, sha256 = %s WHERE id = %s",
                    (new_key, len(new_data), new_digest, doc_id),
                )

            if dest_item_id != item_id:
                next_pos = returned_row(conn.execute(
                    "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
                    (dest_item_id,),
                ))[0]
                conn.execute(
                    "UPDATE agenda_documents SET agenda_item_id = %s, position = %s WHERE id = %s",
                    (dest_item_id, next_pos, doc_id),
                )
                renumber_docs(conn, item_id)

            if body.position is not None:
                ordered_ids = [
                    r["id"]
                    for r in conn.execute(
                        "SELECT id FROM agenda_documents WHERE agenda_item_id = %s ORDER BY position, id",
                        (dest_item_id,),
                    ).fetchall()
                ]
                if doc_id in ordered_ids:
                    ordered_ids.remove(doc_id)
                    target_idx = max(0, min(body.position - 1, len(ordered_ids)))
                    ordered_ids.insert(target_idx, doc_id)
                    for idx, did in enumerate(ordered_ids, start=1):
                        conn.execute(
                            "UPDATE agenda_documents SET position = %s WHERE id = %s",
                            (idx, did),
                        )
            elif dest_item_id != item_id:
                renumber_docs(conn, dest_item_id)

            touch_agenda(conn, agenda_id)
            agenda = load_agenda(conn, agenda_id)

    if new_key and old_key and old_key != new_key:
        remove_storage_objects([old_key])
    return agenda



@router.delete("/{agenda_id}/items/{item_id}/documents/{doc_id}")
def delete_document(
    agenda_id: int, item_id: int, doc_id: int, user: dict = Depends(get_staff_user)
):
    require_not_demo_mode("Deleting agenda documents")
    with pool.connection() as conn, conn.transaction():
        require_agenda_not_finalized(conn, agenda_id)
        conn.execute(
            "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s FOR UPDATE",
            (item_id, agenda_id),
        ).fetchone()
        row = conn.execute(
            "DELETE FROM agenda_documents d USING agenda_items i "
            "WHERE d.id = %s AND d.agenda_item_id = i.id AND i.id = %s AND i.agenda_id = %s "
            "RETURNING d.object_key, d.title, d.filename",
            (doc_id, item_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        renumber_docs(conn, item_id)
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"],
            "agenda.document_deleted",
            "agenda_documents",
            doc_id,
            f"Deleted document '{row['title'] or row['filename']}' from item #{item_id} (agenda #{agenda_id})",
            conn=conn,
        )
        agenda = load_agenda(conn, agenda_id)
        still_referenced = bool(
            row["object_key"] and conn.execute("SELECT 1 FROM agenda_documents WHERE object_key = %s LIMIT 1", (row["object_key"],)).fetchone()
        )
    if not still_referenced:
        remove_storage_objects([row["object_key"]])
    return agenda


@router.get("/{agenda_id}/documents/{doc_id}/download")
def download_document(agenda_id: int, doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT d.filename, d.content_type, d.object_key "
            "FROM agenda_documents d "
            "JOIN agenda_items i ON i.id = d.agenda_item_id "
            "WHERE d.id = %s AND i.agenda_id = %s",
            (doc_id, agenda_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    filename, content_type, object_key = row["filename"], row["content_type"], row["object_key"]
    try:
        obj = document_storage().get_object(document_bucket(), object_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc

    head = obj.read(4096)
    effective_ctype = (
        "text/plain"
        if (content_type or "").lower().startswith("text/markdown")
        else (content_type or "application/octet-stream")
    )
    media_type, disp = safe_inline_media_type(head, effective_ctype)

    def stream():
        try:
            if head:
                yield head
            yield from obj.stream(65536)
        finally:
            obj.close()
            obj.release_conn()

    safe_fn = _SAFE_NAME_RE.sub("_", os.path.basename(filename or "document")).strip("._") or "document"
    return StreamingResponse(
        stream(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{agenda_id}/documents/{doc_id}/pdf")
def view_document_as_pdf(agenda_id: int, doc_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
    if not agenda:
        raise HTTPException(status_code=404, detail="Agenda not found")

    target_item = None
    target_doc = None
    for it in agenda["items"]:
        for d in it["documents"]:
            if d["id"] == doc_id:
                target_item, target_doc = it, d
                break
        if target_doc:
            break
    if not target_doc or target_item is None:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        obj = document_storage().get_object(document_bucket(), target_doc["object_key"])
        try:
            raw = storage_mod.read_object_limited(obj, 50 * 1024 * 1024, detail="Document exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc

    pdf_bytes = render_single_document_pdf(target_item, target_doc, raw)
    raw_base = os.path.splitext(os.path.basename(target_doc["filename"] or "document"))[0]
    base = _SAFE_NAME_RE.sub("_", raw_base).strip("._") or "document"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{base}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
