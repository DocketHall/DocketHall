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

import hashlib
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import tempfile
import time
import zipfile
from datetime import date, datetime, timedelta, UTC
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from psycopg import IntegrityError, sql
from psycopg.types.json import Jsonb
from starlette.background import BackgroundTask

from ..rows import Conn, Row
from ..env import settings as env_settings
from ..storage import document_bucket, document_storage
from ..auth.sessions import require_admin, require_infra_admin, require_recent_reauth
from ..auth.config import require_not_demo_mode
from ..audit import record_audit
from ..integration_queries import merge_provider_config
from ..site_settings.queries import load_backup_reminder, record_backup_time, save_preference_columns
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import get_all_registered_modules, get_module_backup_tables, module_migrations
from ..tenancy import get_current_tenant_slug, strip_tenant_prefix, tenant_object_key
from .. import external_search, storage
from ..webhooks import validate_target_url
from .s3_endpoint import resolve_s3_endpoint_target
from ..migrations import TEXT_MONEY_COLUMNS, stored_cents
from ..constraints import clear_missing_references

logger = logging.getLogger(__name__)
router = APIRouter()

_SPOOL_PREFIX = "dockethall-backup-"


def _spool_dir() -> str | None:
    """Disk-backed directory for archives in progress, or None for the system default.

    /tmp is memory-backed in the container, so a large archive there counts against the
    API's memory limit. The records volume is real disk.
    """
    configured = env_settings.backup_spool_dir.strip()
    records_dir = (env_settings.local_records_dir or "").strip()
    candidates = [configured] if configured else []
    if records_dir and os.path.isdir(records_dir):
        # A sibling of the storage bucket directories, so it is never listed as a stored file.
        candidates.append(os.path.join(records_dir, ".backup-spool"))
    for path in candidates:
        try:
            os.makedirs(path, mode=0o700, exist_ok=True)
        except OSError:
            continue
        if os.access(path, os.W_OK | os.X_OK):
            _remove_stale_spool_files(path)
            return path
    return None


def _remove_stale_spool_files(path: str) -> None:
    """Delete archives left behind by a process that was killed part way."""
    cutoff = time.time() - 24 * 3600
    try:
        entries = list(os.scandir(path))
    except OSError:
        return
    for entry in entries:
        try:
            if entry.name.startswith(_SPOOL_PREFIX) and entry.stat().st_mtime < cutoff:
                os.unlink(entry.path)
        except OSError:
            continue

BACKUP_FORMAT = "dockethall-backup-v1"
_ACCEPTED_BACKUP_FORMATS = {BACKUP_FORMAT, "civicdesk-backup-v1"}
_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_SECRET_CONFIG_KEY_RE = re.compile(r"(secret|password|passwd|token|api_key|apikey|private_key|access_key)", re.IGNORECASE)


def _strip_secret_config_keys(obj):
    """Recursively blank out secret-like keys inside integration JSONB configs before export."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_CONFIG_KEY_RE.search(str(k)):
                out[k] = "" if isinstance(v, str) or v is None else _strip_secret_config_keys(v)
            else:
                out[k] = _strip_secret_config_keys(v)
        return out
    if isinstance(obj, list):
        return [_strip_secret_config_keys(x) for x in obj]
    return obj

# Core table definitions in foreign-key dependency order.
# (table_name, columns, jsonb_columns, has_serial_id)
# Added after archives already existed, so a restore accepts an archive without them.
_OPTIONAL_CORE_TABLES = {"core_job_runs", "core_help_guides"}

# core_outbox is deliberately left out: its rows are waiting messages (bodies may hold one-time links)
# that would be sent again after a restore.
_CORE_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "users",
        ["id", "username", "email", "first_name", "last_name", "title", "password_hash", "role", "permissions", "is_active", "is_default_password", "created_at", "last_login_at", "sso_subject", "email_verified", "totp_secret", "totp_enabled", "totp_last_step"],
        {"permissions"},
        True,
    ),
    (
        "core_modules",
        ["module_id", "enabled", "features", "updated_at"],
        {"features"},
        False,
    ),
    (
        "core_integrations",
        ["provider", "enabled", "api_key", "project_id", "config", "validated_at", "last_status", "updated_by", "updated_at"],
        {"config"},
        False,
    ),
    (
        "core_sla_rules",
        ["rule_key", "label", "module_id", "target_days", "warning_days", "escalation_email", "auto_escalate", "enabled", "updated_by", "updated_at"],
        set(),
        False,
    ),
    (
        "outbound_webhooks",
        ["id", "name", "target_url", "secret", "events", "enabled", "created_by", "created_at", "updated_at"],
        {"events"},
        True,
    ),
    (
        "outbound_webhook_deliveries",
        ["id", "webhook_id", "event_type", "payload", "status_code", "response_body", "success", "error_message", "delivered_at"],
        {"payload"},
        True,
    ),
    (
        "public_subscriptions",
        ["id", "email", "topic", "token", "is_active", "created_at", "phone", "sms_enabled"],
        set(),
        True,
    ),
    (
        "user_notification_resolutions",
        ["user_id", "item_key", "resolved_at"],
        set(),
        False,
    ),
    (
        "accessible_html_companions",
        [
            "id", "source_type", "source_id", "source_object_key", "source_sha256",
            "source_page_count", "title", "language", "html_content", "plain_text",
            "generation_method", "used_ocr", "ai_model", "review_notes", "status",
            "reviewed_by", "reviewed_at", "published_at", "created_by", "created_at", "updated_at",
            "publication", "keep_pdf_reason", "gaps",
        ],
        {"review_notes", "gaps"},
        True,
    ),
    (
        "pdf_triage_status",
        [
            "source_type", "source_id", "triage_status", "exempt_reason",
            "source_sha256", "updated_by", "updated_at", "exemption_type", "document_date", "conditions",
        ],
        {"conditions"},
        False,
    ),
    (
        "pdf_remediation_requests",
        [
            "id", "source_type", "source_id", "document_title", "document_url",
            "requester_name", "requester_email", "notes", "status", "sla_target_days",
            "due_at", "resolution_note", "resolved_by", "resolved_at", "created_at", "updated_at",
            "requester_phone",
        ],
        set(),
        True,
    ),
    (
        "pdf_accessibility_settings",
        [
            "id", "publish_policy", "remediation_sla_days", "updated_by", "updated_at", "compliance_date",
            "contact_name", "contact_title", "contact_phone", "contact_email", "remediation_target",
        ],
        set(),
        False,
    ),
    (
        "pdf_original_versions",
        ["id", "source_type", "source_id", "object_key", "sha256", "size_bytes", "created_by", "created_at"],
        set(),
        True,
    ),
    (
        "pdf_human_reviews",
        ["source_type", "source_id", "source_sha256", "reviewed_by", "note", "reviewed_at"],
        set(),
        False,
    ),
    ("core_job_runs", ["job_key", "last_run_at", "last_error"], set(), False),
    (
        "core_audit_log",
        ["id", "actor_username", "action", "target_type", "target_id", "summary", "created_at"],
        set(),
        True,
    ),
    (
        "core_help_guides",
        ["id", "slug", "title", "category", "audience", "sort_order", "body", "is_published", "base_hash", "updated_by", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "municipal_bills",
        [
            "id", "reference_number", "bill_type", "account_number", "payer_name", "payer_email",
            "service_address", "description", "amount_due_cents", "due_date", "payment_status", "paid_at",
            "payment_method", "payment_ref", "notes", "created_by", "created_at", "updated_at",
            "line_items", "amount_paid_cents", "late_fee_applied", "dispute_status", "dispute_notes", "gl_account_code",
            "statement_meta", "mail_provider", "mail_job_id", "mail_status", "mailed_at",
        ],
        {"line_items", "statement_meta"},
        True,
    ),
    (
        "bill_transactions",
        [
            "id", "bill_id", "kind", "amount_cents", "payment_method",
            "payment_ref", "reason", "recorded_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "billing_automation_settings",
        [
            "id", "auto_late_fees_enabled", "grace_days", "flat_fee_cents",
            "percent_fee", "delinquency_notice_days", "send_emails", "updated_at",
        ],
        set(),
        False,
    ),
    (
        "stripe_processed_sessions",
        ["session_id", "item_type", "item_id", "processed_at"],
        set(),
        False,
    ),
    (
        "unapplied_payments",
        [
            "id", "session_id", "item_type", "item_id", "bill_type", "reference_number",
            "amount_cents", "currency", "reason", "status", "resolution", "resolution_note",
            "resolved_by", "resolved_at", "created_at",
        ],
        set(),
        True,
    ),
    (
        "schema_migrations",
        ["version", "name", "applied_at"],
        set(),
        False,
    ),
]


def get_export_tables() -> list[tuple[str, list[str], set[str], bool]]:
    return _CORE_TABLES + get_module_backup_tables()


def _json_val(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def _toposort_self_ref_rows(rows: list[dict]) -> list[dict]:
    """Order rows with a self-referencing parent_id FK so parents insert before children."""
    ordered: list[dict] = []
    seen_ids: set = set()
    remaining = list(rows)
    while remaining:
        progressed = False
        next_rem: list[dict] = []
        for r in remaining:
            pid = r.get("parent_id")
            if pid is None or pid in seen_ids:
                ordered.append(r)
                if r.get("id") is not None:
                    seen_ids.add(r.get("id"))
                progressed = True
            else:
                next_rem.append(r)
        remaining = next_rem
        if not progressed:
            ordered.extend(remaining)
            break
    return ordered


def _default_fetch_table(conn: Conn, table: str, cols: list[str]) -> list[dict]:
    col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    order_sql = sql.SQL(" ORDER BY id ASC") if "id" in cols else sql.SQL("")
    query = sql.SQL("SELECT {} FROM {}{}").format(col_sql, sql.Identifier(table), order_sql)
    rows = conn.execute(query).fetchall()
    return [{c: _json_val(row[i]) for i, c in enumerate(cols)} for row in rows]


_fetch_table = _default_fetch_table


def _iter_table_rows(conn: Conn, table: str, cols: list[str], *, batch_size: int = 500):
    """Stream table rows via a server-side cursor to avoid loading large tables into memory."""
    if _fetch_table is not _default_fetch_table:
        yield from _fetch_table(conn, table, cols)
        return
    col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    order_sql = sql.SQL(" ORDER BY id ASC") if "id" in cols else sql.SQL("")
    query = sql.SQL("SELECT {} FROM {}{}").format(col_sql, sql.Identifier(table), order_sql)
    with conn.cursor(name=f"export_{table}") as cur:
        cur.itersize = batch_size
        cur.execute(query)
        while True:
            batch = cur.fetchmany(batch_size)
            if not batch:
                break
            for row in batch:
                yield {c: _json_val(row[i]) for i, c in enumerate(cols)}


def _csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    writer = safe_csv_writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _slug(text: str) -> str:
    return _SLUG_RE.sub("_", (text or "").strip()).strip("._") or "untitled"


def _render_agenda_md(agenda: dict, items: list[dict], docs_by_item: dict[int, list[dict]], logs: list[dict]) -> str:  # noqa: C901, PLR0912
    lines = [
        f"# {agenda['title']}",
        "",
        f"- **Body:** {agenda['body'] or '—'}",
        f"- **Meeting Date:** {agenda['meeting_date'] or '—'}",
        f"- **Meeting Time:** {agenda['meeting_time'] or '—'}",
        f"- **Status:** {agenda['status'] or '—'}",
        f"- **Finalized At:** {agenda['finalized_at'] or '—'}",
    ]
    if agenda.get("minutes_attendance"):
        lines.append(f"- **Attendance:** {agenda['minutes_attendance']}")
    if agenda.get("minutes_notes"):
        lines.extend(["", "## Minutes Notes", "", agenda["minutes_notes"]])

    lines.extend(["", "## Agenda Items", ""])
    if not items:
        lines.append("_No items._")
    for it in items:
        lines.append(f"### {it['position']}. {it['title']}")
        if it.get("section"):
            lines.append(f"- **Section:** {it['section']}")
        if it.get("presenter"):
            lines.append(f"- **Presenter:** {it['presenter']}")
        if it.get("revision_status"):
            lines.append(f"- **Revision Status:** {it['revision_status']}")
        if it.get("recommended_motion"):
            lines.append(f"- **Recommended Motion:** {it['recommended_motion']}")
        if it.get("fiscal_impact"):
            lines.append(f"- **Fiscal Impact:** {it['fiscal_impact']}")
        if it.get("description"):
            lines.extend(["", it["description"], ""])
        if any(it.get(k) for k in ("minutes_action", "minutes_motion_by", "minutes_second_by", "minutes_vote", "minutes_notes")):
            lines.append(
                f"- **Minutes:** Action={it.get('minutes_action') or '—'}, "
                f"Motion={it.get('minutes_motion_by') or '—'}, "
                f"Second={it.get('minutes_second_by') or '—'}, "
                f"Vote={it.get('minutes_vote') or '—'}"
            )
            if it.get("minutes_notes"):
                lines.append(f"  - Notes: {it['minutes_notes']}")
        docs = docs_by_item.get(it["id"], [])
        if docs:
            lines.append("- **Attachments:**")
            for d in docs:
                lines.append(f"  - `{d['title']}` (`files/{d['object_key']}`, {d['filename']})")
        lines.append("")

    if logs:
        lines.extend(["## Status Log", ""])
        for lg in logs:
            note = f" — {lg['note']}" if lg.get("note") else ""
            lines.append(f"- `{lg['created_at']}` **{lg['actor_username'] or 'system'}**: {lg['action']}{note}")
    return "\n".join(lines) + "\n"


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


@router.get("/status")
def get_backup_status(_: dict = Depends(require_admin)):
    """Return backup reminder settings and whether a backup is currently overdue."""
    with pool.connection() as conn:
        return load_backup_status(conn)


@router.put("/settings")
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
        f"Updated backup reminder interval to {body.reminder_days} day(s)",
    )
    return status


_HUMAN_EXPORT_TABLES = frozenset({
    "agendas",
    "agenda_items",
    "agenda_documents",
    "agenda_status_log",
    "council_submissions",
    "agenda_preferences",
    "agenda_templates",
})

_OBJECT_KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "agenda_documents": ("object_key",),
    "agendas": ("uploaded_packet_key", "uploaded_minutes_key"),
    "council_submission_documents": ("object_key",),
    "repository_files": ("object_key",),
    "complaint_documents": ("object_key",),
    "permit_documents": ("object_key",),
    "property_surveys": ("object_key",),
    "code_sections": ("object_key",),
    "public_records_requests": ("fulfillment_object_key",),
    "city_notices": ("attachment_key",),
    "blog_categories": ("image_key",),
    "blog_posts": ("image_key",),
    "photo_items": ("object_key",),
    "contractor_licenses": ("coi_object_key",),
    "contractor_documents": ("object_key",),
    "agenda_preferences": ("city_logo_key", "hero_image_key"),
    "accessible_html_companions": ("source_object_key",),
    "pdf_original_versions": ("object_key",),
}


def _sanitize_export_row(tname: str, row: dict) -> dict:
    if tname == "core_integrations":
        nr = dict(row)
        if "api_key" in nr:
            nr["api_key"] = ""
        if isinstance(nr.get("config"), dict):
            nr["config"] = _strip_secret_config_keys(nr["config"])
        return nr
    elif tname == "outbound_webhooks":
        return {**row, "secret": ""} if "secret" in row else row
    elif tname == "public_subscriptions":
        return {**row, "token": ""} if "token" in row else row
    elif tname == "users":
        return {**row, "totp_secret": "", "totp_enabled": False, "totp_last_step": 0}
    return row


def _write_table_json(
    zf: zipfile.ZipFile, conn: Conn, tname: str, cols: list[str], object_keys: list[str], code_section_ids: list[int]
) -> tuple[int, str, list[dict]]:
    """Stream one table into the archive. Returns (count, SHA-256, the rows kept for the readable copies).

    Stored-file keys and code section ids found on the way are added to the two lists.
    """
    arc_table = f"data/{tname}.json"
    hasher = hashlib.sha256()
    rows: list[dict] = []
    count = 0
    key_cols = _OBJECT_KEY_COLUMNS.get(tname, ()) or tuple(
        files.column for module in get_all_registered_modules() for files in module.stored_files if files.table == tname
    )
    keep_human = tname in _HUMAN_EXPORT_TABLES
    is_code_sections = tname == "code_sections"

    with zf.open(arc_table, "w") as out_f:
        out_f.write(b"[")
        hasher.update(b"[")
        first = True
        for raw_row in _iter_table_rows(conn, tname, cols):
            row = _sanitize_export_row(tname, raw_row)
            encoded = json.dumps(row, indent=2).encode("utf-8")
            chunk = (b"\n" if first else b",\n") + encoded
            out_f.write(chunk)
            hasher.update(chunk)
            first = False
            count += 1

            if keep_human:
                rows.append(row)
            for kc in key_cols:
                val = row.get(kc)
                if val:
                    object_keys.append(val)
            if is_code_sections and row.get("id") is not None:
                code_section_ids.append(row["id"])

        tail = b"\n]" if not first else b"]"
        out_f.write(tail)
        hasher.update(tail)
    return count, hasher.hexdigest(), rows


def _write_tables(zf: zipfile.ZipFile, include_users: bool) -> dict:
    """Write every table as JSON, and gather what the rest of the export needs from them."""
    out: dict = {
        "row_counts": {},
        "table_checksums": {},
        "human_tables": {t: [] for t in _HUMAN_EXPORT_TABLES},
        "object_keys": [],
        "code_section_ids": [],
    }
    with pool.connection() as conn, conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        user_names = {
            str(r["id"]): r["username"] for r in conn.execute("SELECT id, username FROM users").fetchall()
        }
        for tname, cols, _, _ in get_export_tables():
            if tname == "users" and not include_users:
                continue
            count, checksum, rows = _write_table_json(
                zf, conn, tname, cols, out["object_keys"], out["code_section_ids"]
            )
            if rows:
                out["human_tables"][tname] = rows
            out["row_counts"][tname] = count
            out["table_checksums"][f"data/{tname}.json"] = checksum
    out["user_names"] = user_names
    return out


def _write_agenda_pages(zf: zipfile.ZipFile, human_tables: dict[str, list[dict]]) -> list[dict]:
    """A readable page per agenda. Returns the items that are not on an agenda."""
    items_by_agenda: dict[int, list[dict]] = {}
    backlog_items: list[dict] = []
    for it in human_tables["agenda_items"]:
        if it["agenda_id"] is None:
            backlog_items.append(it)
        else:
            items_by_agenda.setdefault(it["agenda_id"], []).append(it)
    for lst in items_by_agenda.values():
        lst.sort(key=lambda x: (x["position"], x["id"]))

    docs_by_item: dict[int, list[dict]] = {}
    for d in human_tables["agenda_documents"]:
        docs_by_item.setdefault(d["agenda_item_id"], []).append(d)
    for lst in docs_by_item.values():
        lst.sort(key=lambda x: (x["position"], x["id"]))

    logs_by_agenda: dict[int, list[dict]] = {}
    for lg in human_tables["agenda_status_log"]:
        logs_by_agenda.setdefault(lg["agenda_id"], []).append(lg)

    for ag in human_tables["agendas"]:
        folder = f"{ag['meeting_date'] or 'undated'}_{ag['id']}_{_slug(ag['title'])}"
        md = _render_agenda_md(
            ag,
            items_by_agenda.get(ag["id"], []),
            docs_by_item,
            logs_by_agenda.get(ag["id"], []),
        )
        zf.writestr(f"human/agendas/{folder}/agenda.md", md)
    return backlog_items


def _write_readable_tables(zf: zipfile.ZipFile, human_tables: dict[str, list[dict]], backlog_items: list[dict]) -> None:
    """The to-do and council submission spreadsheets, and the settings as JSON."""
    zf.writestr(
        "human/todos_and_backlog.csv",
        _csv_bytes(
            [
                "id", "title", "todo_status", "target_body", "target_date",
                "assigned_to", "recurrence", "recurrence_month", "section",
                "description", "created_at", "completed_at",
            ],
            [
                [
                    it["id"], it["title"], it["todo_status"], it["target_body"],
                    it["target_date"] or "", it["assigned_to"], it["recurrence"],
                    it["recurrence_month"] or "", it["section"], it["description"],
                    it["created_at"] or "", it["completed_at"] or "",
                ]
                for it in backlog_items
            ],
        ),
    )
    zf.writestr(
        "human/council_submissions.csv",
        _csv_bytes(
            [
                "id", "submitted_username", "title", "status", "target_agenda_id",
                "target_date", "target_note", "accepted_agenda_id",
                "reviewed_username", "review_note", "created_at", "reviewed_at",
            ],
            [
                [
                    s["id"], s["submitted_username"], s["title"], s["status"],
                    s["target_agenda_id"] or "", s["target_date"] or "",
                    s["target_note"], s["accepted_agenda_id"] or "",
                    s["reviewed_username"], s["review_note"],
                    s["created_at"] or "", s["reviewed_at"] or "",
                ]
                for s in human_tables["council_submissions"]
            ],
        ),
    )
    zf.writestr("human/preferences.json", json.dumps(human_tables["agenda_preferences"], indent=2))
    zf.writestr("human/templates.json", json.dumps(human_tables["agenda_templates"], indent=2))


def _add_code_image_keys(storage_client, bucket: str, code_section_ids: list[int], object_keys: list[str]) -> None:
    """Pictures in the city code are found by their folder, not by a column."""
    for sid in code_section_ids:
        try:
            for obj in storage_client.list_objects(bucket, prefix=tenant_object_key(f"codification/images/{sid}/"), recursive=True):
                k = getattr(obj, "object_name", "")
                if k:
                    object_keys.append(k)
        except Exception:
            logger.debug("Failed listing codification images for backup section %s", sid, exc_info=True)


def _export_key_problem(key: str, current_slug: str) -> str | None:
    """Why this stored-file key must not be exported, or None. Keeps one city's files out of another's archive."""
    clean_key = (key or "").strip().lstrip("/")
    if (
        not clean_key
        or "\\" in clean_key
        or "//" in clean_key
        or any(ord(c) < 32 or ord(c) == 127 for c in clean_key)
        or ".." in clean_key.split("/")
    ):
        return f"Skipped invalid object key {key}"
    if current_slug == "default":
        if clean_key.startswith("tenants/"):
            return f"Skipped cross-tenant object key {key}"
    elif not clean_key.startswith(f"tenants/{current_slug}/"):
        return f"Skipped cross-tenant object key {key}"
    return None


def _write_stored_files(
    zf: zipfile.ZipFile, object_keys: list[str], code_section_ids: list[int]
) -> tuple[dict[str, str], list[str]]:
    """Copy the stored files in. Returns their SHA-256 sums and what could not be included."""
    file_checksums: dict[str, str] = {}
    warnings: list[str] = []
    seen_keys: set[str] = set()
    current_slug = get_current_tenant_slug()
    storage_client = document_storage()
    bucket = document_bucket()
    _add_code_image_keys(storage_client, bucket, code_section_ids, object_keys)
    for key in object_keys:
        if key in seen_keys:
            continue
        problem = _export_key_problem(key, current_slug)
        if problem:
            warnings.append(problem)
            continue
        seen_keys.add(key)
        try:
            obj = storage_client.get_object(bucket, key)
            try:
                raw = storage.read_object_limited(obj, 100 * 1024 * 1024)
            finally:
                obj.close()
                obj.release_conn()
            arc_path = f"files/{key}"
            ext = os.path.splitext(key)[1].lower()
            compress = (
                zipfile.ZIP_STORED
                if ext in {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".zip", ".gz"}
                else zipfile.ZIP_DEFLATED
            )
            zf.writestr(arc_path, raw, compress_type=compress)
            file_checksums[arc_path] = hashlib.sha256(raw).hexdigest()
        except Exception as exc:
            logger.warning("A stored file could not be added to the backup", exc_info=True)
            warnings.append(f"Missing storage object {key}: {exc}")
    return file_checksums, warnings


def _write_readme(zf: zipfile.ZipFile, include_users: bool) -> None:
    cred_notice = (
        "\nSECURITY WARNING: This archive includes user password hashes (data/users.json).\n"
        "Store it encrypted at rest and never share it over unencrypted channels.\n"
        if include_users
        else ""
    )
    zf.writestr(
        "README.txt",
        "DocketHall Full Archive\n"
        "======================\n\n"
        "- human/         Human-readable agendas (Markdown), todos/backlog (CSV),\n"
        "                 council submissions (CSV), preferences, and templates.\n"
        "- data/          Machine-reconstructible JSON table exports.\n"
        "- files/         Uploaded document attachments and logo from object storage.\n"
        "- manifest.json  Archive metadata and SHA-256 file checksums.\n"
        + cred_notice
        + "\nTo restore onto a fresh DocketHall instance:\n"
        "Sign in as admin -> Manage Users -> Backup & Restore -> upload this .zip.\n",
    )


def build_backup_zip(include_users: bool, exported_by: str) -> str:
    with tempfile.NamedTemporaryFile(delete=False, prefix=_SPOOL_PREFIX, suffix=".zip", dir=_spool_dir()) as tmp:
        tmp_path = tmp.name

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1. Stream machine-reconstructible JSON tables (never export plaintext integration, webhook, or subscription secrets)
            tables = _write_tables(zf, include_users)
            # 2. Human-readable agendas & attachments index
            backlog_items = _write_agenda_pages(zf, tables["human_tables"])
            # 3. Human-readable CSVs & JSON config
            _write_readable_tables(zf, tables["human_tables"], backlog_items)
            # 4. Binary files from object storage (documents + logo)
            file_checksums, warnings = _write_stored_files(zf, tables["object_keys"], tables["code_section_ids"])
            # 5. Manifest & README
            manifest = {
                "format": BACKUP_FORMAT,
                "exported_at": datetime.now(UTC).isoformat(),
                "exported_by": exported_by,
                "includes_users": include_users,
                # Lets a restore without users give each record back to the right account.
                "user_names": tables["user_names"],
                "row_counts": tables["row_counts"],
                "table_checksums": tables["table_checksums"],
                "file_checksums": file_checksums,
                "warnings": warnings,
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            _write_readme(zf, include_users)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
    return tmp_path


def restore_problems(zip_path: str) -> list[str]:
    """Reasons this archive would be refused, or be incomplete, when restored."""
    problems: list[str] = []
    mib = 1024 * 1024
    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        unpacked = sum(i.file_size for i in infos)
        manifest = json.loads(_read_zip_member_bounded(zf, "manifest.json", MAX_IMPORT_TABLE_JSON_BYTES))
        size = os.path.getsize(zip_path)
        if size > MAX_IMPORT_UPLOAD_BYTES:
            problems.append(
                f"The archive is {size // mib} MB, over the {MAX_IMPORT_UPLOAD_BYTES // mib} MB limit for a restore."
            )
        if unpacked > MAX_IMPORT_DECOMPRESSED_BYTES:
            problems.append(
                f"The archive unpacks to {unpacked // mib} MB, over the "
                f"{MAX_IMPORT_DECOMPRESSED_BYTES // mib} MB limit for a restore."
            )
        for info in infos:
            if info.filename.startswith("data/") and info.file_size > MAX_IMPORT_TABLE_JSON_BYTES:
                problems.append(
                    f"{info.filename} is {info.file_size // mib} MB, over the "
                    f"{MAX_IMPORT_TABLE_JSON_BYTES // mib} MB limit for one table."
                )
    skipped = len(manifest.get("warnings") or [])
    if skipped:
        problems.append(f"{skipped} stored file(s) could not be included; manifest.json lists them.")
    return problems


def record_backup_warning(conn: Conn, problems: list[str]) -> None:
    """Remember what was wrong with the latest backup (or clear it) for the Backup page."""
    text = " ".join(problems)[:1000]
    if text:
        logger.warning("Backup archive has problems: %s", text)
    merge_provider_config(conn, "offsite_backup_policy", {"last_backup_warning": text})


@router.get("/export")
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
    record_audit(user["username"], "backup.exported", "backup", "archive", "Exported full backup archive")

    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return FileResponse(
        tmp_path,
        media_type="application/zip",
        filename=f"dockethall_backup_{stamp}.zip",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        background=BackgroundTask(os.unlink, tmp_path),
    )


MAX_IMPORT_UPLOAD_BYTES = 512 * 1024 * 1024  # 512 MiB upload cap
MAX_IMPORT_DECOMPRESSED_BYTES = 1024 * 1024 * 1024  # 1 GiB zip-bomb guard
MAX_IMPORT_MANIFEST_BYTES = 16 * 1024 * 1024  # 16 MiB manifest.json cap
MAX_IMPORT_TABLE_JSON_BYTES = 128 * 1024 * 1024  # 128 MiB per table JSON cap


def _read_zip_member_bounded(zf: zipfile.ZipFile, arc_path: str, max_bytes: int) -> bytes:
    buf = bytearray()
    with zf.open(arc_path, "r") as mf:
        while chunk := mf.read(64 * 1024):
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
    return bytes(buf)


def _sha256_zip_member(zf: zipfile.ZipFile, arc_path: str, max_bytes: int = MAX_IMPORT_DECOMPRESSED_BYTES) -> tuple[str, int]:
    h = hashlib.sha256()
    read_total = 0
    with zf.open(arc_path, "r") as mf:
        while chunk := mf.read(1024 * 1024):
            read_total += len(chunk)
            if read_total > max_bytes:
                raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
            h.update(chunk)
    return h.hexdigest(), read_total


def _has_unsafe_imported_url(tname: str, row: dict) -> bool:  # noqa: C901, PLR0912
    """Return True if an imported webhook or integration row contains an unvalidated or private/loopback URL."""

    if tname == "outbound_webhooks":
        url = str(row.get("target_url") or "").strip()
        if not url:
            return False
        try:
            validate_target_url(url)
        except Exception:
            logger.debug("Address refused", exc_info=True)
            return True
        return False

    if tname == "core_integrations":
        cfg = row.get("config")
        if not isinstance(cfg, dict):
            return False
        s3_ep = str(cfg.get("s3_endpoint") or "").strip()
        if s3_ep:
            try:
                resolve_s3_endpoint_target(s3_ep, require_https=False)
            except Exception:
                logger.debug("Address refused", exc_info=True)
                return True
        for key in ("api_url", "webhook_url", "endpoint", "url"):
            u = str(cfg.get(key) or "").strip()
            if u:
                try:
                    external_search.validate_public_url(u)
                except Exception:
                    logger.debug("Address refused", exc_info=True)
                    return True
        ext_urls = cfg.get("external_search_urls")
        if isinstance(ext_urls, list):
            for u in ext_urls:
                su = str(u or "").strip()
                if su:
                    try:
                        external_search.validate_public_url(su)
                    except Exception:
                        logger.debug("Address refused", exc_info=True)
                        return True
    return False


# Integer references to users.id whose names do not end in "user_id".
_USER_ID_COLUMNS = frozenset({"created_by", "uploaded_by", "submitted_by", "reviewed_by"})


def _map_archived_user_ids(manifest: dict, current_users: list[Row]) -> dict[int, int]:
    """Map user ids in an archive without users to the same people's ids on this site.

    Ids are reassigned when a site is rebuilt, so accounts are matched by username. Older
    archives carry no usernames; an id from one is trusted only if the account that has it
    now already existed when the archive was made.
    """
    names = manifest.get("user_names")
    if isinstance(names, dict):
        by_name = {str(u["username"]).strip().lower(): u["id"] for u in current_users}
        mapped: dict[int, int] = {}
        for old_id, name in names.items():
            new_id = by_name.get(str(name).strip().lower())
            if new_id is not None and str(old_id).isdigit():
                mapped[int(old_id)] = new_id
        return mapped
    try:
        exported_at = datetime.fromisoformat(str(manifest.get("exported_at") or ""))
    except ValueError:
        return {}
    if exported_at.tzinfo is None:
        exported_at = exported_at.replace(tzinfo=UTC)
    return {u["id"]: u["id"] for u in current_users if u["created_at"] and u["created_at"] <= exported_at}


def _read_manifest(zf: zipfile.ZipFile) -> tuple[dict, set[str], int]:
    """Returns the manifest, the member names and the bytes unpacked so far."""
    total_uncompressed = sum(info.file_size for info in zf.infolist())
    if total_uncompressed > MAX_IMPORT_DECOMPRESSED_BYTES:
        raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
    names = set(zf.namelist())
    if "manifest.json" not in names:
        raise HTTPException(status_code=400, detail="Archive is missing manifest.json")
    manifest_bytes = _read_zip_member_bounded(zf, "manifest.json", MAX_IMPORT_MANIFEST_BYTES)
    actual_decompressed = len(manifest_bytes)
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if not isinstance(manifest, dict) or manifest.get("format") not in _ACCEPTED_BACKUP_FORMATS:
        raise HTTPException(status_code=400, detail="Unsupported backup archive format")
    return manifest, names, actual_decompressed


def _verify_stored_files(
    zf: zipfile.ZipFile, manifest: dict, names: set[str], actual_decompressed: int
) -> tuple[list[tuple[str, str, int]], int]:
    """Check every stored file before anything changes. Returns (member, key, length) and the bytes unpacked."""
    raw_file_checksums = manifest.get("file_checksums")
    if raw_file_checksums is None:
        raw_file_checksums = {}
    if not isinstance(raw_file_checksums, dict):
        raise HTTPException(status_code=400, detail="Archive manifest file_checksums must be an object")
    file_keys_to_restore: list[tuple[str, str, int]] = []
    for arc_path, expected_sha in raw_file_checksums.items():
        if arc_path not in names:
            raise HTTPException(status_code=400, detail=f"Archive missing file: {arc_path}")
        info = zf.getinfo(arc_path)
        remaining_budget = max(0, MAX_IMPORT_DECOMPRESSED_BYTES - actual_decompressed)
        actual_sha, member_bytes = _sha256_zip_member(zf, arc_path, max_bytes=remaining_budget)
        actual_decompressed += member_bytes
        if member_bytes != info.file_size:
            raise HTTPException(status_code=400, detail=f"Size mismatch for {arc_path}")
        if actual_sha != expected_sha:
            raise HTTPException(status_code=400, detail=f"Checksum mismatch for {arc_path}")
        if arc_path.startswith("files/"):
            raw_key = arc_path[len("files/"):]
            try:
                stripped = strip_tenant_prefix(raw_key)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            key = tenant_object_key(stripped)
            if not key:
                raise HTTPException(status_code=400, detail=f"Invalid object key: {raw_key}")
            file_keys_to_restore.append((arc_path, key, member_bytes))
    return file_keys_to_restore, actual_decompressed


def _convert_text_money(tname: str, rows: list[dict]) -> None:
    """Archives made before amounts were stored as cents hold them as text."""
    for table, old, new in TEXT_MONEY_COLUMNS:
        if table != tname:
            continue
        for row in rows:
            if old not in row or new in row:
                continue
            where = f"{table}.{old} of row {row.get('id')} in the archive"
            try:
                row[new] = stored_cents(row[old], where)
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Nothing was restored: {where} is {str(row[old])[:80]!r}, which cannot be read as an exact amount",
                ) from None


def _read_archived_tables(
    zf: zipfile.ZipFile, manifest: dict, names: set[str], export_tables: list, has_users: bool, actual_decompressed: int
) -> dict[str, list[dict]]:
    """The rows of each table to restore, each file checked against the manifest."""
    raw_table_checksums = manifest.get("table_checksums")
    if not isinstance(raw_table_checksums, dict) or not raw_table_checksums:
        raise HTTPException(status_code=400, detail="Archive manifest is missing table_checksums")
    table_rows: dict[str, list[dict]] = {}
    core_names = {t for t, _, _, _ in _CORE_TABLES}
    for tname, _, _, _ in export_tables:
        if tname == "users" and not has_users:
            continue
        path = f"data/{tname}.json"
        if path not in names:
            if tname in core_names and tname not in _OPTIONAL_CORE_TABLES:
                raise HTTPException(status_code=400, detail=f"Archive missing {path}")
            continue
        expected_tbl_sha = raw_table_checksums.get(path)
        if not isinstance(expected_tbl_sha, str) or not expected_tbl_sha:
            raise HTTPException(status_code=400, detail=f"Archive manifest missing checksum for {path}")
        remaining_budget = max(0, MAX_IMPORT_DECOMPRESSED_BYTES - actual_decompressed)
        tbl_bytes = _read_zip_member_bounded(zf, path, min(MAX_IMPORT_TABLE_JSON_BYTES, remaining_budget))
        actual_decompressed += len(tbl_bytes)
        if hashlib.sha256(tbl_bytes).hexdigest() != expected_tbl_sha:
            raise HTTPException(status_code=400, detail=f"Checksum mismatch for {path}")
        parsed_rows = json.loads(tbl_bytes.decode("utf-8"))
        if not isinstance(parsed_rows, list) or any(not isinstance(r, dict) for r in parsed_rows):
            raise HTTPException(status_code=400, detail=f"Invalid table payload structure in {path}")
        _convert_text_money(tname, parsed_rows)
        table_rows[tname] = parsed_rows
    return table_rows


def _require_active_admin(users: list[dict]) -> None:
    """Restoring the users table must not leave the site without anyone who can manage it."""
    if not any(
        (r.get("role") or "").strip().lower() == "admin" and bool(r.get("is_active"))
        for r in users
    ):
        raise HTTPException(
            status_code=400,
            detail="Archive users.json must contain at least one active admin user",
        )


_OBJECT_KEY_VALUE_COLUMNS = frozenset({
    "object_key", "coi_object_key", "city_logo_key", "hero_image_key", "fulfillment_object_key",
    "attachment_key", "uploaded_packet_key", "uploaded_minutes_key", "image_key", "source_object_key",
})


def _restored_account_id(c: str, v, user_id_map: dict[int, int]):
    """In an archive without users, point references at the same people here."""
    if (c in _USER_ID_COLUMNS or c == "user_id" or c.endswith("_user_id")) and isinstance(v, int):
        return user_id_map.get(v)
    return v


def _restored_object_key(v: str) -> str:
    try:
        return tenant_object_key(strip_tenant_prefix(v))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _must_stay_off(tname: str, row: dict) -> bool:
    """Whether an imported webhook or integration has to be left disabled."""
    if _has_unsafe_imported_url(tname, row):
        return True
    if tname == "outbound_webhooks" and not str(row.get("secret") or "").strip():
        return True
    return (
        tname == "core_integrations"
        and not str(row.get("api_key") or "").strip()
        and row.get("provider") not in ("offsite_backup_policy",)
    )


def _restored_value(tname: str, c: str, v, jsonb_cols):
    """Fill what older archives leave empty, and wrap JSON columns."""
    if c == "email" and v is None:
        v = ""
    if tname == "public_subscriptions" and c == "token" and not v:
        v = secrets.token_urlsafe(24)
    if c == "node_type" and not v:
        v = "section"
    if c in jsonb_cols:
        if v is None and c == "permissions":
            v = []
        if v is not None:
            v = Jsonb(v)
    return v


def _restored_row(
    tname: str, cols: list[str], jsonb_cols, row: dict, has_users: bool, user_id_map: dict[int, int]
) -> tuple:
    vals = []
    for c in cols:
        v = row.get(c)
        if not has_users:
            v = _restored_account_id(c, v, user_id_map)
        if c in _OBJECT_KEY_VALUE_COLUMNS and isinstance(v, str) and v:
            v = _restored_object_key(v)
        if tname in ("outbound_webhooks", "core_integrations") and c == "enabled" and _must_stay_off(tname, row):
            v = False
        vals.append(_restored_value(tname, c, v, jsonb_cols))
    return tuple(vals)


def _restore_table(
    conn: Conn, tname: str, cols: list[str], jsonb_cols, has_serial: bool, rows: list[dict],
    has_users: bool, user_id_map: dict[int, int],
) -> None:
    """Insert one table's rows and move its id sequence past them."""
    if "parent_id" in cols:
        rows = _toposort_self_ref_rows(rows)
    col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in cols)
    insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(tname), col_sql, placeholders
    )
    for row in rows:
        if (
            not has_users
            and tname in ("permit_watchers", "user_notification_resolutions")
            and row.get("user_id") not in user_id_map
        ):
            continue
        conn.execute(insert_sql, _restored_row(tname, cols, jsonb_cols, row, has_users, user_id_map))

    if has_serial:
        t_ident = sql.Identifier(tname)
        conn.execute(
            sql.SQL(
                "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                "COALESCE((SELECT MAX(id) FROM {}), 1), "
                "(SELECT COUNT(*) > 0 FROM {}))"
            ).format(t_ident, t_ident),
            (tname,),
        )


def _restore_database(
    manifest: dict, table_rows: dict[str, list[dict]], export_tables: list, has_users: bool
) -> None:
    """Replace the tables in one transaction, committed before any file is uploaded."""
    with pool.connection() as conn:
        user_id_map: dict[int, int] = {}
        if not has_users:
            user_id_map = _map_archived_user_ids(
                manifest, conn.execute("SELECT id, username, created_at FROM users").fetchall()
            )
        else:
            conn.execute("TRUNCATE TABLE sessions, password_reset_tokens, oidc_states CASCADE")

        # Which migrations have run describes these tables, not the archived rows, so it stays.
        export_tables = [entry for entry in export_tables if entry[0] != "schema_migrations"]
        truncate_targets = [t for t, _, _, _ in reversed(export_tables) if (t != "users" or has_users)]
        conn.execute(
            sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(
                sql.SQL(", ").join(sql.Identifier(t) for t in truncate_targets)
            )
        )
        # Some references name a table that is filled later, so they are checked at commit.
        conn.execute("SET CONSTRAINTS ALL DEFERRED")
        for tname, cols, jsonb_cols, has_serial in export_tables:
            rows = table_rows.get(tname)
            if not rows:
                continue
            _restore_table(conn, tname, cols, jsonb_cols, has_serial, rows, has_users, user_id_map)
        made_with = {row.get("version") for row in table_rows.get("schema_migrations", [])}
        for migration in module_migrations():
            if migration.repeat_on_restore and migration.version not in made_with:
                migration.apply(conn)


def _restore_stored_files(zf: zipfile.ZipFile, file_keys_to_restore: list[tuple[str, str, int]]) -> int:
    storage_client = document_storage()
    bucket = document_bucket()
    restored_files = 0
    for arc_path, key, verified_len in file_keys_to_restore:
        info = zf.getinfo(arc_path)
        ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        with zf.open(info, "r") as mf:
            storage_client.put_object(bucket, key, mf, length=verified_len, content_type=ctype)
        restored_files += 1
    return restored_files


def _restore_archive_sync(tmp_path: str, user: dict) -> dict:
    """Validate backup ZIP, restore database tables, and upload restored files to object storage."""
    if not zipfile.is_zipfile(tmp_path):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid .zip archive")

    with zipfile.ZipFile(tmp_path, "r") as zf:
        manifest, names, unpacked = _read_manifest(zf)
        # Verify binary checksums before modifying state (streaming to avoid memory spikes)
        file_keys_to_restore, unpacked = _verify_stored_files(zf, manifest, names, unpacked)
        has_users = ("data/users.json" in names) and (user["role"] == "admin")
        export_tables = get_export_tables()
        table_rows = _read_archived_tables(zf, manifest, names, export_tables, has_users, unpacked)
        if has_users:
            _require_active_admin(table_rows.get("users", []))
        # Commit Postgres restore before uploading files so table locks and pool connections
        # are not held across object-storage network I/O.
        clear_missing_references(table_rows, has_users)
        try:
            _restore_database(manifest, table_rows, export_tables, has_users)
        except IntegrityError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Nothing was restored: the archive holds data the database does not allow ({exc.diag.message_primary})",
            ) from None
        restored_files = _restore_stored_files(zf, file_keys_to_restore)

    return {
        "status": "restored",
        "restored_by": user["username"],
        "includes_users": has_users,
        "row_counts": {k: len(v) for k, v in table_rows.items()},
        "restored_files": restored_files,
    }


@router.post("/import")
async def import_archive(
    file: UploadFile = File(...),
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    """Reconstruct DocketHall database and stored files from a backup .zip archive."""
    require_not_demo_mode("Backup import")
    tmp = tempfile.NamedTemporaryFile(delete=False, prefix=_SPOOL_PREFIX, suffix=".zip", dir=_spool_dir())  # noqa: SIM115
    tmp_path = tmp.name

    def _restore_and_audit() -> dict:
        result = _restore_archive_sync(tmp_path, user)
        record_audit(
            user["username"],
            "backup.imported",
            "backup",
            "archive",
            f"Restored backup archive ({len(result['row_counts'])} tables, {result['restored_files']} files, "
            f"includes_users={result['includes_users']})",
        )
        return result

    try:
        total_written = 0
        while chunk := await file.read(1024 * 1024):
            total_written += len(chunk)
            if total_written > MAX_IMPORT_UPLOAD_BYTES:
                tmp.close()
                raise HTTPException(status_code=413, detail="Backup archive exceeds maximum upload size")
            tmp.write(chunk)
        tmp.close()

        return await run_in_threadpool(_restore_and_audit)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


_DEFAULT_BACKUP_POLICY = {
    "enabled": False,
    "schedule_frequency": "daily",
    "target_type": "local_s3",
    "s3_endpoint": "",
    "s3_bucket": "",
    "s3_prefix": "backups/",
    "s3_access_key": "",
    "s3_secure": True,
    "retain_backups_count": 30,
    "retention_enabled": False,
    "retention_complaints_years": 0,
    "retention_foia_years": 0,
    "retention_audit_years": 0,
    "last_offsite_backup_at": None,
    "last_offsite_key": "",
    "last_retention_run_at": None,
}
