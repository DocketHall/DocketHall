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

"""Admin Storage & Orphaned Files inspection and cleanup endpoints."""

from contextlib import suppress
import logging
import re
from datetime import datetime, timedelta, UTC

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.errors import UndefinedTable
from pydantic import BaseModel, Field

from ..answers.paging import Search
from ..storage import document_bucket, document_storage, removals
from ..audit import record_audit
from ..auth.sessions import require_infra_admin, require_recent_reauth
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..tenancy import get_current_tenant_slug, tenant_object_key
from ..registry.file_use import file_columns, unused_files
from ..registry.module_parts import StoredFiles
from ..registry import get_all_registered_modules
from ..db.rows import Conn
from ..saving.ask_first import ask_first
from ..text.words import counted
from .answers import PurgeResultOut, StorageListingOut, StorageObjectOut

logger = logging.getLogger(__name__)
router = APIRouter()

# A web version names the file it was made from, and goes on naming it after that file is taken off its record.
_WEB_VERSION = "Web version: "

# Listed here so that staff see what the file was, but it does not keep the file: see ``file_use``.
_WEB_VERSIONS = StoredFiles(
    "accessible_html_companions", "source_object_key", f"{_WEB_VERSION}{{label}}", "source_type || ':' || source_id::text"
)


def _add_ref(refs: dict[str, list[str]], key: str, label: str) -> None:
    clean = (key or "").strip().lstrip("/")
    if not clean:
        return
    bucket = refs.setdefault(clean, [])
    if label not in bucket:
        bucket.append(label)


def _add_column_refs(conn: Conn, refs: dict[str, list[str]]) -> None:
    """The files named in a column of a table."""
    for files in (*file_columns(), _WEB_VERSIONS):
        sql_query = f"SELECT {files.column} AS key, {files.label_sql} AS label FROM {files.table} WHERE {files.column} <> ''"
        try:
            with conn.transaction():
                rows = conn.execute(sql_query).fetchall()
            for r in rows:
                label = files.label.format(label=r["label"])
                _add_ref(refs, r["key"], label)
                with suppress(ValueError):  # Some rows name the file without the city's folder.
                    _add_ref(refs, tenant_object_key(r["key"]), label)
                if files.table == "agenda_documents" and files.column == "object_key" and r["key"].lower().endswith(".pdf"):
                    sidecar = f"{r['key']}.source.json"
                    _add_ref(refs, sidecar, label)
                    with suppress(ValueError):
                        _add_ref(refs, tenant_object_key(sidecar), label)
        except UndefinedTable:
            logger.debug("Skipping unbootstrapped table in storage ref query %s", sql_query, exc_info=True)


def _add_embedded_refs(conn: Conn, refs: dict[str, list[str]]) -> None:
    """The files named only in text."""
    for module in get_all_registered_modules():
        if embedded := module.files.embedded:
            try:
                with conn.transaction():
                    found = embedded.find(conn)
                for key, label in found:
                    _add_ref(refs, tenant_object_key(key), label)
                    _add_ref(refs, key, label)
            except UndefinedTable:
                logger.debug("Skipping files embedded in the text of %s", module.id, exc_info=True)


def _offsite_backup_prefix(conn: Conn) -> str:
    backup_prefix = "backups/"
    try:
        with conn.transaction():
            row = conn.execute(
                "SELECT config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
            ).fetchone()
        if row and isinstance(row[0], dict):
            raw_prefix = (row[0].get("s3_prefix") or "backups/").strip().lstrip("/")
            if raw_prefix and not raw_prefix.endswith("/"):
                raw_prefix += "/"
            if raw_prefix:
                backup_prefix = raw_prefix
    except UndefinedTable:
        logger.debug("Skipping core_integrations offsite backup prefix lookup", exc_info=True)
    return backup_prefix


def _collect_referenced_keys(conn: Conn) -> tuple[dict[str, list[str]], str]:
    """Return (referenced_key -> [labels], offsite_backup_prefix) for the active tenant."""
    refs: dict[str, list[str]] = {}
    _add_column_refs(conn, refs)
    _add_embedded_refs(conn, refs)
    backup_prefix = _offsite_backup_prefix(conn)
    tenant = get_current_tenant_slug()
    return refs, f"{backup_prefix}{tenant}/"


def _strip_tenant_prefix(key: str) -> str:
    norm = (key or "").lstrip("/")
    if norm.startswith("tenants/"):
        parts = norm.split("/", 2)
        if len(parts) == 3:
            return parts[2]
    return norm


def _infer_module(key: str) -> str:
    rel = _strip_tenant_prefix(key)
    prefix = rel.split("/", 1)[0] if "/" in rel else rel
    folders = {"branding": "Site Branding", "backups": "Offsite Backups"}
    for m in get_all_registered_modules():
        folders |= ({m.id: m.name} if m.files.stored else {}) | m.files.folders
    return folders.get(prefix, "Other")


def _list_tenant_objects() -> list:
    slug = get_current_tenant_slug()
    prefix = "" if slug == "default" else f"tenants/{slug}/"
    objs = document_storage().list_objects(document_bucket(), prefix=prefix, recursive=True)
    if slug == "default":
        return [o for o in objs if not (getattr(o, "object_name", "").lstrip("/").startswith("tenants/"))]
    return list(objs)


def _validate_tenant_key(key: str) -> str:
    clean = (key or "").strip().lstrip("/")
    if (
        not clean
        or "\\" in clean
        or "//" in clean
        or any(ord(c) < 32 or ord(c) == 127 for c in clean)
        or ".." in clean.split("/")
    ):
        raise HTTPException(status_code=400, detail="Invalid storage object key")
    slug = get_current_tenant_slug()
    if slug == "default":
        if clean.startswith("tenants/"):
            raise HTTPException(status_code=403, detail="Cannot access cross-tenant storage key")
    else:
        if not clean.startswith(f"tenants/{slug}/"):
            raise HTTPException(status_code=403, detail="Cannot access cross-tenant storage key")
    return clean


def _saved_copies(conn: Conn) -> list[tuple[re.Pattern[str], set[int], str]]:
    """For each kind of file made from a table's rows: the pattern of its keys, the ids of the rows, and its label."""
    found = []
    for copies in (c for module in get_all_registered_modules() for c in module.files.saved_copies):
        try:
            with conn.transaction():
                ids = {int(row[0]) for row in conn.execute(f"SELECT id FROM {copies.table}").fetchall()}
            found.append((re.compile(copies.key), ids, copies.label))
        except UndefinedTable:
            logger.debug("Skipping %s lookup in storage scan", copies.table, exc_info=True)
    return found


def _used_by(key: str, refs: dict[str, list[str]], backup_prefix: str, saved_copies: list[tuple[re.Pattern[str], set[int], str]]) -> list[str]:
    """What uses the file, or nothing if it can be deleted."""
    labels = list(refs.get(key, []))
    rel_key = _strip_tenant_prefix(key)
    if rel_key.startswith((backup_prefix, "backups/")) and "Offsite backup snapshot" not in labels:
        labels.append("Offsite backup snapshot")
    for pattern, ids, label in saved_copies:
        match = pattern.match(rel_key)
        if match and int(match.group(1)) in ids and label not in labels:
            labels.append(label)
    return labels


def _scan_storage(grace_hours: int) -> tuple[dict, list[dict]]:
    with pool.connection() as conn:
        refs, backup_prefix = _collect_referenced_keys(conn)
        saved_copies = _saved_copies(conn)
    cutoff = datetime.now(UTC) - timedelta(hours=max(0, grace_hours))
    items: list[dict] = []
    summary = {
        "total_count": 0,
        "total_bytes": 0,
        "referenced_count": 0,
        "referenced_bytes": 0,
        "orphaned_count": 0,
        "orphaned_bytes": 0,
        "recent_count": 0,
        "recent_bytes": 0,
        "grace_hours": grace_hours,
    }

    for obj in _list_tenant_objects():
        key = (getattr(obj, "object_name", "") or "").lstrip("/")
        if not key:
            continue
        size = int(getattr(obj, "size", 0) or 0)
        lm = getattr(obj, "last_modified", None)
        if isinstance(lm, datetime) and lm.tzinfo is None:
            lm = lm.replace(tzinfo=UTC)

        ref_labels = _used_by(key, refs, backup_prefix, saved_copies)
        if ref_labels:
            status = "referenced"
            summary["referenced_count"] += 1
            summary["referenced_bytes"] += size
        elif grace_hours > 0 and isinstance(lm, datetime) and lm >= cutoff:
            status = "recent"
            summary["recent_count"] += 1
            summary["recent_bytes"] += size
        else:
            status = "orphaned"
            summary["orphaned_count"] += 1
            summary["orphaned_bytes"] += size

        summary["total_count"] += 1
        summary["total_bytes"] += size
        items.append({
            "key": key,
            "size_bytes": size,
            "last_modified": lm.isoformat() if isinstance(lm, datetime) else None,
            "module": _infer_module(key),
            "status": status,
            "references": ref_labels,
        })

    rank = {"orphaned": 0, "recent": 1, "referenced": 2}
    items.sort(key=lambda it: (rank.get(it["status"], 9), it["last_modified"] or ""), reverse=False)
    return summary, items


def retry_failed_removals() -> None:
    """Try again to delete the files that could not be deleted when their records were."""
    try:
        with pool.connection() as conn:
            keys = removals.due(conn, 200)
    except UndefinedTable:  # a city that is not set up yet
        return
    if not keys:
        return
    with pool.connection() as conn:
        # Such as after a restore, which may bring back a record and its file.
        unused = unused_files(conn, keys)
        used = [key for key in keys if key not in unused]
        removals.forget(conn, used)
    client, bucket = document_storage(), document_bucket()
    removed: list[str] = []
    failed: list[tuple[str, str]] = []
    for key in unused:
        try:
            client.remove_object(bucket, key)
            removed.append(key)
        except Exception as exc:
            logger.warning("Still could not delete a stored file", exc_info=True)
            failed.append((key, removals.describe(exc)))
    with pool.connection() as conn:
        removals.forget(conn, removed)
        for key, error in failed:
            removals.put_off(conn, key, error)


def _waiting_removals() -> list[dict]:
    with pool.connection() as conn:
        rows = removals.waiting(conn, 500)
    return [
        {"key": r["object_key"], "queued_at": r["queued_at"].isoformat(), "attempts": r["attempts"], "last_error": r["last_error"]}
        for r in rows
    ]


@router.get("/storage", response_model=StorageListingOut, response_model_exclude_unset=True)
def list_storage_objects(
    status: str = Query("all", pattern="^(all|orphaned|referenced|recent)$"),
    q: Search = "",
    grace_hours: int = Query(24, ge=0, le=720),
    _: dict = Depends(require_infra_admin),
):
    """List object storage files, their reference status, and orphan summary."""
    summary, items = _scan_storage(grace_hours)

    if status != "all":
        items = [it for it in items if it["status"] == status]
    needle = q.strip().lower()
    if needle:
        items = [
            it for it in items
            if needle in it["key"].lower()
            or needle in it["module"].lower()
            or any(needle in r.lower() for r in it["references"])
        ]
    return {"summary": summary, "items": items, "waiting_removals": _waiting_removals()}


@router.delete("/storage/object", response_model=StorageObjectOut, response_model_exclude_unset=True)
def delete_storage_object(
    request: Request,
    key: str = Query(..., min_length=1, max_length=512),
    user: dict = Depends(require_infra_admin),
):
    """Delete one stored file. For a file that something still uses, the person says why."""
    require_not_demo_mode("Deleting storage objects")
    clean_key = _validate_tenant_key(key)
    with pool.connection() as conn:
        refs, backup_prefix = _collect_referenced_keys(conn)
        ref_labels = _used_by(clean_key, refs, backup_prefix, _saved_copies(conn))
    reason = ""
    if ref_labels:
        require_recent_reauth(request)
        reason = ask_first(
            "delete_used_file", f"Delete {clean_key} although it is still used?", button="Delete File", danger=True,
            because=[f"It is used by: {', '.join(ref_labels[:3])}.", "Whoever opens it there gets an error. This cannot be undone."],
            reason="Why it is deleted",
        )
    else:
        ask_first(
            "delete_file", f"Delete the unused file {clean_key}?", because="This cannot be undone.", button="Delete File", danger=True,
        )

    document_storage().remove_object(document_bucket(), clean_key)
    with pool.connection() as conn:
        removals.forget(conn, [clean_key])
        record_audit(
            user["username"],
            "backup.storage_delete",
            "storage_object",
            clean_key,
            f"Deleted storage object {clean_key}" + (f", which was still used: {reason}" if ref_labels else ""),
            conn=conn,
        )
    return {"deleted": True, "key": clean_key, "was_referenced": bool(ref_labels)}


class PurgeOrphansIn(BaseModel):
    grace_hours: int = Field(24, ge=1, le=720)


@router.post("/storage/purge-orphans", response_model=PurgeResultOut, response_model_exclude_unset=True)
def purge_orphaned_storage(
    body: PurgeOrphansIn,
    request: Request,
    user: dict = Depends(require_infra_admin),
):
    """Delete every stored file that nothing uses and that is older than grace_hours."""
    require_not_demo_mode("Purging orphaned storage")
    require_recent_reauth(request)
    _, items = _scan_storage(body.grace_hours)
    orphans = [it for it in items if it["status"] == "orphaned"]
    total_bytes = sum(it["size_bytes"] for it in orphans)

    if orphans:
        ask_first(
            "purge_files", f"Delete {len(orphans):,} unused {'file' if len(orphans) == 1 else 'files'}?", button="Delete Files", danger=True,
            because=[f"Together they take {total_bytes / 1_000_000:,.1f} MB. Nothing uses them.", "This cannot be undone."],
        )
    client = document_storage()
    bucket = document_bucket()
    deleted_count = 0
    freed_bytes = 0
    failed_count = 0
    removed: list[str] = []
    for it in orphans:
        try:
            client.remove_object(bucket, it["key"])
            removed.append(it["key"])
            deleted_count += 1
            freed_bytes += it["size_bytes"]
        except Exception:
            failed_count += 1
            logger.warning("Failed purging orphaned object %s", it["key"], exc_info=True)
    with pool.connection() as conn:
        removals.forget(conn, removed)

        record_audit(
            user["username"],
            "backup.storage_purge",
            "storage_object",
            "orphans",
            f"Purged {counted(deleted_count, 'orphaned storage object')} ({freed_bytes} bytes, grace={body.grace_hours}h)",
            conn=conn,
        )
    return {
        "deleted_count": deleted_count,
        "freed_bytes": freed_bytes,
        "failed_count": failed_count,
    }
