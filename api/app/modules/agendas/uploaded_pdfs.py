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

"""A packet or minutes PDF made elsewhere, uploaded to be served instead of the one made here."""
import hashlib
import io
import os
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from psycopg import sql

from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_to_delete, ask_to_replace
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import is_full_admin
from ...db import pool
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn, Row
from ...storage import AGENDA_PDF, document_bucket, document_storage, read_upload_now, staged_object, validate_document_upload
from ...tenancy import tenant_object_key
from .finality import is_final, minutes_locked
from .helpers import get_staff_user, log_agenda_event
from .schema import _SAFE_NAME_RE, extract_pdf_text
from .scheduled import require_ready_if_scheduled
from . import pdf_sizes
from .staff_answers import PacketUploadedOut, MinutesUploadedOut, UploadedMinutesRemovedOut, UploadedPacketRemovedOut

router = APIRouter()


_STANDALONE_PDF_KINDS = {
    "packet": {
        "key_col": "uploaded_packet_key",
        "name_col": "uploaded_packet_name",
        "text_col": "uploaded_packet_text",
        "has_field": "has_uploaded_packet",
        "name_field": "uploaded_packet_name",
        "default_filename": "agenda_packet.pdf",
        "key_prefix": "uploaded_packet",
        "upload_event": "packet_uploaded",
        "upload_label": "agenda",
        "revert_event": "packet_reverted",
        "revert_note": "Reverted to assembled agenda packet",
    },
    "minutes": {
        "key_col": "uploaded_minutes_key",
        "name_col": "uploaded_minutes_name",
        "text_col": "uploaded_minutes_text",
        "has_field": "has_uploaded_minutes",
        "name_field": "uploaded_minutes_name",
        "default_filename": "agenda_minutes.pdf",
        "key_prefix": "uploaded_minutes",
        "upload_event": "minutes_uploaded",
        "upload_label": "minutes",
        "revert_event": "minutes_reverted",
        "revert_note": "Reverted to generated minutes PDF",
    },
}


def _require_replaceable(
    conn: Conn, agenda: Row, user: dict, kind: str, change: str
) -> None:
    """Only an administrator changes the packet of a finalized agenda, or approved minutes."""
    if kind == "packet" and not is_full_admin(user) and is_final(conn, agenda):
        raise HTTPException(status_code=409, detail=f"Published agenda packet PDF can only be {change} by an administrator")
    if kind == "minutes" and minutes_locked(agenda, user):
        raise HTTPException(status_code=409, detail=f"Approved minutes PDF can only be {change} by an administrator")


def _read_pdf(file: UploadFile) -> bytes:
    raw = read_upload_now(file, AGENDA_PDF)
    validate_document_upload(file.filename or "", raw, kind=AGENDA_PDF)
    return raw


def _safe_pdf_name(filename: str | None, default_name: str) -> str:
    name = _SAFE_NAME_RE.sub("_", os.path.basename(filename or default_name)).strip("._") or default_name
    return name if name.lower().endswith(".pdf") else f"{name}.pdf"


def _upload_standalone_agenda_pdf(
    agenda_id: int,
    file: UploadFile,
    user: dict,
    kind: Literal["packet", "minutes"],
) -> dict:
    """Validate, store, and attach a pre-built standalone PDF (packet or minutes) to an agenda."""
    require_not_demo_mode(f"Uploading agenda {kind} PDF")
    cfg = _STANDALONE_PDF_KINDS[kind]
    raw = _read_pdf(file)
    orig_name = _safe_pdf_name(file.filename, cfg["default_filename"])

    key_col = cfg["key_col"]
    name_col = cfg["name_col"]
    text_col = cfg["text_col"]
    with pool.connection() as conn:
        pre = conn.execute(
            "SELECT status, finalized_at, minutes_status FROM agendas WHERE id = %s",
            (agenda_id,),
        ).fetchone()
        if not pre:
            raise HTTPException(status_code=404, detail="Agenda not found")
        _require_replaceable(conn, pre, user, kind, "replaced")
        check = pdf_companions.enforce_pdf_upload_policy(
            conn,
            user,
            f"agenda_{kind}",
            agenda_id,
            raw,
            filename=orig_name,
        )

    new_key = tenant_object_key(f"agendas/{agenda_id}/{cfg['key_prefix']}_{uuid.uuid4().hex[:10]}.pdf")
    with staged_object(document_storage(), document_bucket(), new_key, io.BytesIO(raw), length=len(raw), content_type="application/pdf"):
        extracted_text = extract_pdf_text(raw)

        note = f"Uploaded standalone {cfg['upload_label']} PDF '{orig_name}'"
        old_key = ""
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                sql.SQL("SELECT {} AS object_key, {} AS name, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(
                    sql.Identifier(key_col), sql.Identifier(name_col)
                ),
                (agenda_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Agenda not found")
            _require_replaceable(conn, row, user, kind, "replaced")
            old_key = row["object_key"] or ""
            ask_to_replace(row["name"] if old_key else "", orig_name)
            conn.execute(
                sql.SQL(
                    "UPDATE agendas SET {} = %s, {} = %s, {} = %s, updated_at = now() WHERE id = %s"
                ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
                (new_key, orig_name, extracted_text, agenda_id),
            )
            pdf_companions.mark_companion_stale_if_changed(conn, f"agenda_{kind}", agenda_id, hashlib.sha256(raw).hexdigest())
            pdf_sizes.remember(conn, agenda_id, kind, len(raw))
            originals = pdf_companions.forget_originals(conn, f"agenda_{kind}", [agenda_id])
            log_agenda_event(conn, agenda_id, cfg["upload_event"], user["username"], note)
            pdf_companions.record_override(conn, user, f"agenda_{kind}", agenda_id, check)
            record_audit(user["username"], f"agenda.{cfg['upload_event']}", "agendas", agenda_id, note, conn=conn)

    remove_unused_files(originals)
    if old_key and old_key != new_key:
        remove_unused_files([old_key])
    return {cfg["has_field"]: True, cfg["name_field"]: orig_name, "upload_check": check}


def _clear_standalone_agenda_pdf(
    agenda_id: int,
    user: dict,
    kind: Literal["packet", "minutes"],
) -> dict:
    """Remove a standalone uploaded PDF (packet or minutes) and revert to generated output."""
    cfg = _STANDALONE_PDF_KINDS[kind]
    key_col = cfg["key_col"]
    name_col = cfg["name_col"]
    text_col = cfg["text_col"]
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            sql.SQL("SELECT {} AS object_key, {} AS name, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(
                sql.Identifier(key_col), sql.Identifier(name_col)
            ),
            (agenda_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agenda not found")
        _require_replaceable(conn, row, user, kind, "reverted")
        old_key = row["object_key"] or ""
        if old_key:
            ask_to_delete(f"the uploaded PDF {row['name']}", because=["The one DocketHall makes is used instead."])
        conn.execute(
            sql.SQL(
                "UPDATE agendas SET {} = '', {} = '', {} = '', updated_at = now() WHERE id = %s"
            ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
            (agenda_id,),
        )
        if kind == "packet" and old_key:  # The items' own files were not looked at while it was used instead of them.
            require_ready_if_scheduled(conn, agenda_id, user)
        pdf_sizes.forget(conn, agenda_id, kind)
        originals = pdf_companions.forget_originals(conn, f"agenda_{kind}", [agenda_id])
        if old_key:
            log_agenda_event(conn, agenda_id, cfg["revert_event"], user["username"], cfg["revert_note"])
        record_audit(user["username"], f"agenda.{cfg['revert_event']}", "agendas", agenda_id, cfg["revert_note"], conn=conn)

    remove_unused_files(originals)
    if old_key:
        remove_unused_files([old_key])
    return {cfg["has_field"]: False, cfg["name_field"]: ""}


@router.post("/{agenda_id}/packet-pdf", response_model=PacketUploadedOut, response_model_exclude_unset=True)
def upload_existing_agenda_packet_pdf(
    agenda_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built agenda PDF to serve directly without assembling items."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "packet")


@router.delete("/{agenda_id}/packet-pdf", response_model=UploadedPacketRemovedOut, response_model_exclude_unset=True)
def clear_uploaded_agenda_packet_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded packet PDF and revert to assembled packet generation."""
    # audit-exempt: _clear_standalone_agenda_pdf calls record_audit()
    require_not_demo_mode("Deleting uploaded agenda packets")
    return _clear_standalone_agenda_pdf(agenda_id, user, "packet")


@router.post("/{agenda_id}/minutes-pdf", response_model=MinutesUploadedOut, response_model_exclude_unset=True)
def upload_existing_minutes_pdf(
    agenda_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(get_staff_user),
):
    """Upload a single pre-built minutes PDF to serve directly instead of generating minutes."""
    return _upload_standalone_agenda_pdf(agenda_id, file, user, "minutes")


@router.delete("/{agenda_id}/minutes-pdf", response_model=UploadedMinutesRemovedOut, response_model_exclude_unset=True)
def clear_uploaded_minutes_pdf(
    agenda_id: int,
    user: dict = Depends(get_staff_user),
):
    """Remove the standalone uploaded minutes PDF and revert to generated minutes PDF."""
    # audit-exempt: _clear_standalone_agenda_pdf calls record_audit()
    require_not_demo_mode("Deleting uploaded minutes PDFs")
    return _clear_standalone_agenda_pdf(agenda_id, user, "minutes")
