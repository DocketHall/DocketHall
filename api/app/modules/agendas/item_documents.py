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

"""Adding, deleting and reading the files attached to agenda items.

Changing one is in ``document_edits``.
"""
import hashlib
import io
import json
import os
from typing import Any
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response, StreamingResponse

from ...refusals import Conflict, NotFound
from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...values.dates import date_text, in_words, passed_date
from ...text.words import words_for
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...storage import (
    AGENDA_FILE,
    document_bucket,
    document_storage,
    open_stored_file,
    read_upload,
    safe_inline_media_type,
    staged_object,
    StoredFile,
    StoredFileResponse,
)
from ...tenancy import tenant_object_key
from ...values.field_errors import field_error
from ...pdf.ua import is_placeholder_alt
from . import item_document_queries, item_queries, late_items
from .agenda_pdf import render_legislative_document_pdf, render_single_document_pdf
from .finality import require_agenda_not_finalized
from .helpers import load_agenda, load_preferences, renumber_docs, touch_agenda, validate_doc
from .models import GenerateDocIn, TextDocIn
from .own_boards import get_agenda_manager
from .schema import AGENDA_IMAGE, _SAFE_NAME_RE
from .services import files_of
from .staff_answers import AgendaDetailOut


router = APIRouter()


@router.post(
    "/{agenda_id}/items/{item_id}/documents", status_code=201,
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def upload_document(
    agenda_id: int,
    item_id: int,
    file: UploadFile = File(...),
    title: str = Form("", max_length=300),
    alt_text: str = Form("", max_length=2000),
    user: dict = Depends(get_agenda_manager),
):
    require_not_demo_mode("Uploading agenda documents")
    data = read_upload(file, AGENDA_FILE)
    safe_name, content_type = validate_doc(file.filename or "", data)
    doc_title = title.strip() or safe_name
    digest = hashlib.sha256(data).hexdigest()

    def _store_document() -> dict:
        with pool.connection() as conn:
            goes_out = late_items.require_item_takes_files(conn, agenda_id, item_id)
            if any(goes_out) and AGENDA_IMAGE.search(safe_name) and is_placeholder_alt(alt_text):
                when = "is published, so residents see it at once" if goes_out.public else "publishes by itself, so nothing asks for it later"
                raise field_error(f"Describe the picture. This agenda {when}.", "alt_text")
            # harmless: the locked check below refuses an item of another agenda before anything is saved
            if not item_queries.is_on_agenda(conn, agenda_id, item_id):
                raise NotFound("Agenda item not found")
            is_pdf = content_type == "application/pdf"
            check: dict[str, Any] | None
            doc_a11y_ok: bool | None
            if is_pdf:
                check = (
                    pdf_companions.enforce_pdf_upload_policy(conn, user, "agenda_document", 0, data, filename=safe_name) if any(goes_out)
                    else pdf_companions.check_draft_pdf_upload(conn, data, filename=safe_name)
                )
                doc_a11y_ok = bool(check["compliant"])
            else:
                check = pdf_companions.enforce_document_upload_policy(conn, user, "agenda_document", 0, data, filename=safe_name)
                doc_a11y_ok = None

        object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
        with (
            staged_object(
                document_storage(),
                document_bucket(),
                object_key,
                io.BytesIO(data),
                length=len(data),
                content_type=content_type,
            ),
            pool.connection() as conn,
            conn.transaction(),
        ):
            # Published or scheduled in the meantime: the file has not had the checks of a public one.
            if late_items.require_item_takes_files(conn, agenda_id, item_id) != goes_out:
                raise Conflict("This agenda was just published, scheduled or reopened. Upload the file again.")
            if not item_queries.lock_item(conn, agenda_id, item_id):
                raise NotFound("Agenda item not found")
            doc_id = item_document_queries.insert_document(conn, {
                "agenda_item_id": item_id,
                "position": item_document_queries.next_document_position(conn, item_id),
                "title": doc_title,
                "filename": safe_name,
                "content_type": content_type,
                "size_bytes": len(data),
                "sha256": digest,
                "object_key": object_key,
                "uploaded_by": user["id"],
                "alt_text": alt_text.strip() if isinstance(alt_text, str) else "",
                "accessibility_ok": doc_a11y_ok,
            })
            pdf_companions.record_override(conn, user, "agenda_document", doc_id, check)
            touch_agenda(conn, agenda_id)
            if goes_out.public:
                late_items.note_late_file(conn, agenda_id, doc_id, doc_title, user)
            loaded = load_agenda(conn, agenda_id)
            if loaded is None:
                raise NotFound("Agenda not found")
            return {**loaded, "upload_check": check}

    return _store_document()


@router.post(
    "/{agenda_id}/items/{item_id}/text-documents", status_code=201,
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def create_text_document(
    agenda_id: int,
    item_id: int,
    body: TextDocIn,
    user: dict = Depends(get_agenda_manager),
):
    require_not_demo_mode("Creating agenda text documents")
    doc_title = body.title.strip()
    text = body.content

    data = text.encode("utf-8")
    slug = _SAFE_NAME_RE.sub("_", doc_title).strip("._") or "note"
    safe_name = f"{slug[:60]}.txt"
    digest = hashlib.sha256(data).hexdigest()

    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        # harmless: the locked check below refuses an item of another agenda with the same answer
        if not item_queries.is_on_agenda(conn, agenda_id, item_id):
            raise NotFound("Agenda item not found")

    object_key = tenant_object_key(f"agendas/{agenda_id}/{item_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    with (
        staged_object(
            document_storage(),
            document_bucket(),
            object_key,
            io.BytesIO(data),
            length=len(data),
            content_type="text/plain; charset=utf-8",
        ),
        pool.connection() as conn,
        conn.transaction(),
    ):
        require_agenda_not_finalized(conn, agenda_id)
        if not item_queries.lock_item(conn, agenda_id, item_id):
            raise NotFound("Agenda item not found")
        item_document_queries.insert_document(conn, {
            "agenda_item_id": item_id,
            "position": item_document_queries.next_document_position(conn, item_id),
            "title": doc_title,
            "filename": safe_name,
            "content_type": "text/plain; charset=utf-8",
            "size_bytes": len(data),
            "sha256": digest,
            "object_key": object_key,
            "uploaded_by": user["id"],
        })
        touch_agenda(conn, agenda_id)
        return load_agenda(conn, agenda_id)


@router.post(
    "/{agenda_id}/items/{item_id}/generate-document", status_code=201,
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def generate_document_from_template(
    agenda_id: int,
    item_id: int,
    body: GenerateDocIn,
    user: dict = Depends(get_agenda_manager),
):
    require_not_demo_mode("Generating agenda documents")
    doc_title = body.title.strip()
    raw_body = body.body.strip()

    doc_num = body.doc_number.strip()
    eff_date = date_text(body.effective_date, field="effective_date")

    with pool.connection() as conn:
        require_agenda_not_finalized(conn, agenda_id)
        ag_row = item_queries.agenda_date(conn, agenda_id)
        # harmless: require_agenda_not_finalized has already refused an agenda that does not exist
        if not ag_row:
            raise NotFound("Agenda not found")
        # harmless: the locked check below refuses an item of another agenda with the same answer
        if not item_queries.is_on_agenda(conn, agenda_id, item_id):
            raise NotFound("Agenda item not found")

        prefs = load_preferences(conn)

    city_name = (prefs.get("city_name") or prefs.get("city_title") or "Municipality").strip()
    city_name_bare = city_name[8:].strip() if city_name.lower().startswith("city of ") else city_name
    meeting_date_str = str(ag_row["meeting_date"]) if ag_row["meeting_date"] else ""
    rendered_body = (
        raw_body
        .replace("{{city_name}}", city_name)
        .replace("{{doc_number}}", doc_num or "TBD")
        .replace("{{title}}", doc_title)
        .replace("{{meeting_date}}", in_words(meeting_date_str) or "TBD")
        .replace("{{effective_date}}", in_words(eff_date or meeting_date_str) or "upon adoption")
        .replace("{{effective_clause}}", f"on {in_words(eff_date)}" if eff_date else "from and after its passage and publication")
        .replace("{{passed_date}}", passed_date(meeting_date_str))
        .replace("{{city_name_caps}}", city_name_bare.upper())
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
    source_meta = json.dumps({
        "doc_kind": body.doc_kind,
        "doc_number": doc_num,
        "number_line": f"{words_for('agenda_document', body.doc_kind).upper()} NO. {doc_num or 'TBD'}",
        "title": doc_title,
        "body": rendered_body,
        "signatory_primary": body.signatory_primary,
        "signatory_secondary": body.signatory_secondary,
        "attested": "Attested",
    }).encode("utf-8")
    with (
        staged_object(
            document_storage(),
            document_bucket(),
            object_key,
            io.BytesIO(pdf_bytes),
            length=len(pdf_bytes),
            content_type="application/pdf",
        ),
        staged_object(
            document_storage(),
            document_bucket(),
            f"{object_key}.source.json",
            io.BytesIO(source_meta),
            length=len(source_meta),
            content_type="application/json",
        ),
        pool.connection() as conn,
        conn.transaction(),
    ):
        require_agenda_not_finalized(conn, agenda_id)
        if not item_queries.lock_item(conn, agenda_id, item_id):
            raise NotFound("Agenda item not found")
        doc_id = item_document_queries.insert_document(conn, {
            "agenda_item_id": item_id,
            "position": item_document_queries.next_document_position(conn, item_id),
            "title": label,
            "filename": safe_name,
            "content_type": "application/pdf",
            "size_bytes": len(pdf_bytes),
            "sha256": digest,
            "object_key": object_key,
            "uploaded_by": user["id"],
            "accessibility_ok": True,
        })
        if doc_num:
            item_queries.set_ordinance_number(conn, agenda_id, item_id, doc_num)
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"],
            "agenda.document_generated",
            "agenda_documents",
            doc_id,
            f"Generated {body.doc_kind} '{label}' on item #{item_id} (agenda #{agenda_id})",
            conn=conn,
        )
        return load_agenda(conn, agenda_id)


@router.delete(
    "/{agenda_id}/items/{item_id}/documents/{doc_id}",
    response_model=AgendaDetailOut, response_model_exclude_unset=True,
)
def delete_document(
    agenda_id: int, item_id: int, doc_id: int, user: dict = Depends(get_agenda_manager)
):
    require_not_demo_mode("Deleting agenda documents")
    with pool.connection() as conn, conn.transaction():
        public = late_items.require_item_takes_files(conn, agenda_id, item_id).public
        # harmless: only takes a lock; the delete below checks the item and its agenda itself
        item_queries.lock_item(conn, agenda_id, item_id)
        row = item_document_queries.delete_document(conn, agenda_id, item_id, doc_id)
        if not row:
            raise NotFound("Document not found")
        name = row["title"] or row["filename"]
        ask_to_delete(f"the document “{name}”", because=["Residents can read it now."] if public else [])
        renumber_docs(conn, item_id)
        touch_agenda(conn, agenda_id)
        record_audit(
            user["username"],
            "agenda.document_deleted",
            "agenda_documents",
            doc_id,
            f"Deleted document '{name}' from item #{item_id} (agenda #{agenda_id})",
            conn=conn,
        )
        if public:
            late_items.note_late_file_removed(conn, agenda_id, name, user)
        agenda = load_agenda(conn, agenda_id)
        keys = files_of(conn, [row])
    remove_unused_files(keys)
    return agenda


@router.get("/{agenda_id}/documents/{doc_id}/download", response_class=Response)
def download_document(agenda_id: int, doc_id: int, _: dict = Depends(get_agenda_manager)):
    with pool.connection() as conn:
        row = item_document_queries.document_on_agenda(conn, agenda_id, doc_id)
    if not row:
        raise NotFound("Document not found")

    filename, content_type, object_key = row["filename"], row["content_type"], row["object_key"]
    try:
        obj = document_storage().get_object(document_bucket(), object_key)
    except Exception as exc:
        raise NotFound("Document file not found") from exc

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


def _item_and_document(agenda_id: int, doc_id: int) -> tuple[dict, dict]:
    with pool.connection() as conn:
        agenda = load_agenda(conn, agenda_id)
    if not agenda:
        raise NotFound("Agenda not found")

    for item in agenda["items"]:
        for doc in item["documents"]:
            if doc["id"] == doc_id:
                return item, doc
    raise NotFound("Document not found")


def _open_document(doc: dict) -> StoredFile:
    return open_stored_file(
        doc["object_key"], 50 * 1024 * 1024, missing="Document file not found", too_large="Document exceeds size limit"
    )


def _made_into_pdf(item: dict, doc: dict) -> bytes:
    stored = _open_document(doc)
    try:
        raw = b"".join(stored.chunks())
    finally:
        stored.close()
    return render_single_document_pdf(item, doc, raw)


def document_as_pdf(agenda_id: int, doc_id: int) -> bytes:
    return _made_into_pdf(*_item_and_document(agenda_id, doc_id))


@router.get("/{agenda_id}/documents/{doc_id}/pdf", response_class=Response)
def view_document_as_pdf(agenda_id: int, doc_id: int, _: dict = Depends(get_agenda_manager)):
    item, doc = _item_and_document(agenda_id, doc_id)
    raw_base = os.path.splitext(os.path.basename(doc["filename"] or "document"))[0]
    base = _SAFE_NAME_RE.sub("_", raw_base).strip("._") or "document"
    headers = {
        "Content-Disposition": f'inline; filename="{base}.pdf"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }
    if doc["doc_type"] == "PDF":  # sent as it is, in pieces, so that slow downloads do not fill the memory
        return StoredFileResponse(_open_document(doc), media_type="application/pdf", headers=headers)
    return Response(content=_made_into_pdf(item, doc), media_type="application/pdf", headers=headers)
