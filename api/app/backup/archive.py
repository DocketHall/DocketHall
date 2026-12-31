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

"""The routes of the Backup page's download and upload, and of its reminder."""
import os
import tempfile
from datetime import datetime, timedelta, UTC
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from ..audit import record_audit, record_event
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from ..db import pool
from ..db.rows import Conn
from ..site_settings.queries import load_backup_reminder, record_backup_time, save_preference_columns
from .export import build_backup_zip, record_backup_warning, restore_problems
from .restore import open_encrypted, restore_archive
from .spool import SPOOL_PREFIX, spool_dir
from ..saving.ask_first import ask_first
from ..storage import BACKUP_ARCHIVE
from ..text.words import counted
from .answers import BackupStatusOut, RestoreResultOut


router = APIRouter()


class BackupSettingsIn(BaseModel):
    reminder_days: int = Field(ge=0, le=3650)


def load_backup_status(conn: Conn) -> dict:
    row = load_backup_reminder(conn)
    days = int(row["backup_reminder_days"]) if row and row["backup_reminder_days"] is not None else 0
    last_at = row["last_backup_at"] if row else None
    now = datetime.now(UTC)
    days_since = None
    overdue = False
    if last_at is not None:
        if last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=UTC)
        days_since = max(0, int((now - last_at).total_seconds() // 86400))
    if days > 0:
        overdue = last_at is None or (now - last_at) >= timedelta(days=days)
    return {
        "reminder_days": days,
        "last_backup_at": last_at.isoformat() if last_at else None,
        "days_since_backup": days_since,
        "overdue": overdue,
    }


@router.get("/status", response_model=BackupStatusOut, response_model_exclude_unset=True)
def get_backup_status(_: dict = Depends(require_admin)):
    """Return backup reminder settings and whether a backup is currently overdue."""
    with pool.connection() as conn:
        return load_backup_status(conn)


@router.put("/settings", response_model=BackupStatusOut, response_model_exclude_unset=True)
def update_backup_settings(body: BackupSettingsIn, admin: dict = Depends(require_admin)):
    """Update the backup reminder interval in days (0 disables the reminder)."""
    require_not_demo_mode("Updating backup settings")
    with pool.connection() as conn:
        save_preference_columns(conn, {"backup_reminder_days": body.reminder_days})
        status = load_backup_status(conn)
        record_audit(
            admin["username"],
            "backup.settings_updated",
            "backup",
            "settings",
            f"Updated backup reminder interval to {counted(body.reminder_days, 'day')}",
            conn=conn,
        )
    return status


@router.get("/export", response_class=Response)
def export_archive(
    request: Request,
    include_users: bool = True,
    user: dict = Depends(require_infra_admin),
):
    """Export all DocketHall data in a human-readable and machine-reconstructible .zip archive."""
    require_not_demo_mode("Backup export")
    require_recent_reauth(request)
    tmp_path = build_backup_zip(include_users=include_users, exported_by=user["username"])

    with pool.connection() as conn:
        record_backup_time(conn)
        record_backup_warning(conn, restore_problems(tmp_path))
        record_audit(user["username"], "backup.exported", "backup", "archive", "Exported full backup archive", conn=conn)

    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return FileResponse(
        tmp_path,
        media_type="application/zip",
        filename=f"dockethall_backup_{stamp}.zip",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        background=BackgroundTask(os.unlink, tmp_path),
    )


def _ask_to_replace_everything() -> None:
    ask_first(
        "restore_archive", "Replace everything with this archive?", button="Replace Everything", danger=True,
        because=[
            "All current data in every module is replaced: agendas, permits, complaints, records, billing, pages, settings, "
            "user accounts, and uploaded files.",
            "Anything added since the archive was made is lost, and everyone is signed out.",
            "Archives hold no passwords, keys or two-factor settings: this server keeps the ones it has where they still match, "
            "and the rest must be entered again.",
            "This cannot be undone. Download a backup first if you may need the current data.",
        ],
    )


@router.post("/import", response_model=RestoreResultOut, response_model_exclude_unset=True)
async def import_archive(
    file: UploadFile = File(...),
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
    archive_password: Annotated[str, Form(max_length=256)] = "",
):
    """Reconstruct DocketHall database and stored files from a backup .zip archive, encrypted or not."""
    require_not_demo_mode("Backup import")
    tmp_path = ""

    def _restore_and_audit() -> dict:
        nonlocal tmp_path
        tmp_path = open_encrypted(tmp_path, archive_password.strip())
        result = restore_archive(tmp_path, user, _ask_to_replace_everything)
        record_event(
            user["username"],
            "backup.imported",
            "backup",
            "archive",
            f"Restored backup archive ({len(result['row_counts'])} tables, {result['restored_files']} files, "
            f"includes_users={result['includes_users']}, missing from the archive={len(result['warnings'])})",
        )
        return result

    try:
        with tempfile.NamedTemporaryFile(delete=False, prefix=SPOOL_PREFIX, suffix=".zip", dir=spool_dir()) as tmp:
            tmp_path = tmp.name
            total_written = 0
            while chunk := await file.read(1024 * 1024):
                total_written += len(chunk)
                if total_written > BACKUP_ARCHIVE.max_bytes:
                    raise HTTPException(status_code=413, detail=BACKUP_ARCHIVE.too_large)
                tmp.write(chunk)

        return await run_in_threadpool(_restore_and_audit)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
