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

import logging
import re
from datetime import datetime, timedelta, UTC

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.errors import UndefinedTable
from pydantic import BaseModel, Field

from ..storage import document_bucket, document_storage
from ..audit import record_audit
from ..auth.sessions import require_infra_admin, require_recent_reauth
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..tenancy import get_current_tenant_slug, tenant_object_key
from ..registry import get_all_registered_modules
from ..rows import Conn

logger = logging.getLogger(__name__)
router = APIRouter()

_CODIF_INLINE_IMG_RE = re.compile(
    r"/api/codification/images/(\d+)/([a-f0-9]{12}\.(?:png|jpg|gif|webp))"
)

_KEY_REF_SPECS: list[tuple[str, str]] = [
    (
        "SELECT object_key AS key, COALESCE(NULLIF(filename, ''), NULLIF(title, ''), id::text) AS label "
        "FROM agenda_documents WHERE object_key <> ''",
        "Agenda document: {label}",
    ),
    (
        "SELECT uploaded_packet_key AS key, id::text AS label FROM agendas WHERE uploaded_packet_key <> ''",
        "Agenda #{label} uploaded packet",
    ),
    (
        "SELECT uploaded_minutes_key AS key, id::text AS label FROM agendas WHERE uploaded_minutes_key <> ''",
        "Agenda #{label} uploaded minutes",
    ),
    (
        "SELECT object_key AS key, COALESCE(NULLIF(filename, ''), id::text) AS label "
        "FROM council_submission_documents WHERE object_key <> ''",
        "Council submission: {label}",
    ),
    (
        "SELECT city_logo_key AS key, 'city logo' AS label FROM agenda_preferences WHERE city_logo_key <> ''",
        "Site branding: {label}",
    ),
    (
        "SELECT hero_image_key AS key, 'hero image' AS label FROM agenda_preferences WHERE hero_image_key <> ''",
        "Site branding: {label}",
    ),
    (
        "SELECT object_key AS key, COALESCE(NULLIF(filename, ''), id::text) AS label "
        "FROM repository_files WHERE object_key <> ''",
        "Records repository: {label}",
    ),
    (
        "SELECT fulfillment_object_key AS key, id::text AS label "
        "FROM public_records_requests WHERE fulfillment_object_key <> ''",
        "FOIA request #{label} fulfillment",
    ),
    (
        "SELECT attachment_key AS key, id::text AS label FROM city_notices WHERE attachment_key <> ''",
        "City notice #{label} attachment",
    ),
    (
        "SELECT image_key AS key, id::text AS label FROM blog_categories WHERE image_key <> ''",
        "Blog category #{label} image",
    ),
    (
        "SELECT image_key AS key, id::text AS label FROM blog_posts WHERE image_key <> ''",
        "Blog post #{label} image",
    ),
    (
        "SELECT object_key AS key, COALESCE(NULLIF(section_number, ''), id::text) AS label "
        "FROM code_sections WHERE object_key <> ''",
        "City Code §{label} PDF",
    ),
    (
        "SELECT object_key AS key, COALESCE(NULLIF(filename, ''), NULLIF(title, ''), id::text) AS label "
        "FROM photo_items WHERE object_key <> ''",
        "Photo gallery: {label}",
    ),
    (
        "SELECT object_key AS key, ('#' || permit_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)) AS label "
        "FROM permit_documents WHERE object_key <> ''",
        "Permit {label}",
    ),
    (
        "SELECT coi_object_key AS key, id::text AS label FROM contractor_licenses WHERE coi_object_key <> ''",
        "Contractor #{label} active COI",
    ),
    (
        "SELECT object_key AS key, ('#' || contractor_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)) AS label "
        "FROM contractor_documents WHERE object_key <> ''",
        "Contractor {label}",
    ),
    (
        "SELECT object_key AS key, ('#' || complaint_id::text || ' ' || COALESCE(NULLIF(filename, ''), id::text)) AS label "
        "FROM complaint_documents WHERE object_key <> ''",
        "Complaint {label}",
    ),
    (
        "SELECT object_key AS key, COALESCE(NULLIF(filename, ''), id::text) AS label "
        "FROM property_surveys WHERE object_key <> ''",
        "Property survey: {label}",
    ),
    (
        "SELECT source_object_key AS key, source_type || ':' || source_id::text AS label "
        "FROM accessible_html_companions WHERE source_object_key <> ''",
        "Accessible HTML companion: {label}",
    ),
    (
        "SELECT attachment_key AS key, order_number AS label FROM spot_orders WHERE attachment_key <> ''",
        "Spot reservation {label}",
    ),
    (
        "SELECT object_key AS key, source_type || ':' || source_id::text AS label "
        "FROM pdf_original_versions WHERE object_key <> ''",
        "Original file kept before an accessibility update: {label}",
    ),
]


def _add_ref(refs: dict[str, list[str]], key: str, label: str) -> None:
    clean = (key or "").strip().lstrip("/")
    if not clean:
        return
    bucket = refs.setdefault(clean, [])
    if label not in bucket:
        bucket.append(label)


def _collect_referenced_keys(conn: Conn) -> tuple[dict[str, list[str]], str]:  # noqa: C901, PLR0912
    """Return (referenced_key -> [labels], offsite_backup_prefix) for the active tenant."""
    refs: dict[str, list[str]] = {}
    of_modules = [
        (
            f"SELECT {files.column} AS key, {files.label_sql} AS label FROM {files.table} WHERE {files.column} <> ''",
            files.label,
        )
        for module in get_all_registered_modules() for files in module.stored_files
    ]
    for sql_query, fmt in (*_KEY_REF_SPECS, *of_modules):
        try:
            with conn.transaction():
                rows = conn.execute(sql_query).fetchall()
            for r in rows:
                _add_ref(refs, r["key"], fmt.format(label=r["label"]))
        except UndefinedTable:
            logger.debug("Skipping unbootstrapped table in storage ref query %s", sql_query, exc_info=True)

    # Inline markdown images embedded in City Code sections & revision history
    try:
        with conn.transaction():
            sec_rows = conn.execute(
                "SELECT id, section_number, body FROM code_sections WHERE body LIKE '%/api/codification/images/%'"
            ).fetchall()
        for r in sec_rows:
            sec_id, sec_num, body = r["id"], r["section_number"], r["body"]
            for img_sec_id, fname in _CODIF_INLINE_IMG_RE.findall(body or ""):
                raw_key = f"codification/images/{img_sec_id}/{fname}"
                label = f"City Code §{sec_num or sec_id} inline image"
                _add_ref(refs, tenant_object_key(raw_key), label)
                _add_ref(refs, raw_key, label)
    except UndefinedTable:
        logger.debug("Skipping code_sections inline image scan", exc_info=True)

    try:
        with conn.transaction():
            rev_rows = conn.execute(
                "SELECT section_id, previous_body, new_body FROM code_revisions "
                "WHERE previous_body LIKE '%/api/codification/images/%' "
                "OR new_body LIKE '%/api/codification/images/%'"
            ).fetchall()
        for r in rev_rows:
            sec_id, prev_body, new_body = r["section_id"], r["previous_body"], r["new_body"]
            for txt in (prev_body or "", new_body or ""):
                for img_sec_id, fname in _CODIF_INLINE_IMG_RE.findall(txt):
                    raw_key = f"codification/images/{img_sec_id}/{fname}"
                    label = f"City Code revision history (section #{sec_id})"
                    _add_ref(refs, tenant_object_key(raw_key), label)
                    _add_ref(refs, raw_key, label)
    except UndefinedTable:
        logger.debug("Skipping code_revisions inline image scan", exc_info=True)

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
    tenant = get_current_tenant_slug() or "default"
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
    mapping = {
        "agendas": "Agendas & Minutes",
        "backlog": "Agendas & Minutes",
        "submissions": "Agendas & Minutes",
        "branding": "Site Branding",
        "records": "Records & FOIA",
        "foia": "Records & FOIA",
        "notices": "City Notices",
        "blog": "Blog",
        "codification": "City Code",
        "gallery": "Photo Gallery",
        "permits": "Permits & Contractors",
        "surveys": "Permits & Contractors",
        "contractors": "Permits & Contractors",
        "complaints": "311 & Code Enforcement",
        "backups": "Offsite Backups",
    }
    names = {m.id: m.name for m in get_all_registered_modules() if m.stored_files}
    return mapping.get(prefix) or names.get(prefix, "Other")


def _list_tenant_objects() -> list:
    slug = get_current_tenant_slug() or "default"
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
    slug = get_current_tenant_slug() or "default"
    if slug == "default":
        if clean.startswith("tenants/"):
            raise HTTPException(status_code=403, detail="Cannot access cross-tenant storage key")
    else:
        if not clean.startswith(f"tenants/{slug}/"):
            raise HTTPException(status_code=403, detail="Cannot access cross-tenant storage key")
    return clean


_AGENDA_PDF_CACHE_RE = re.compile(r"^agendas/(\d+)/pdf_cache/[a-z0-9_]+\.pdf$")


def _scan_storage(grace_hours: int) -> tuple[dict, list[dict]]:
    with pool.connection() as conn:
        refs, backup_prefix = _collect_referenced_keys(conn)
        existing_agenda_ids: set[int] = set()
        try:
            with conn.transaction():
                for row in conn.execute("SELECT id FROM agendas").fetchall():
                    existing_agenda_ids.add(int(row[0]))
        except UndefinedTable:
            logger.debug("Skipping agendas table lookup in storage scan", exc_info=True)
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

        ref_labels = list(refs.get(key, []))
        rel_key = _strip_tenant_prefix(key)
        if (
            (rel_key.startswith(backup_prefix) or rel_key.startswith("backups/"))
            and "Offsite backup snapshot" not in ref_labels
        ):
            ref_labels.append("Offsite backup snapshot")
        cache_m = _AGENDA_PDF_CACHE_RE.match(rel_key)
        if cache_m and int(cache_m.group(1)) in existing_agenda_ids and "Finalized agenda PDF cache" not in ref_labels:
            ref_labels.append("Finalized agenda PDF cache")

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


@router.get("/storage")
def list_storage_objects(
    status: str = Query("all", pattern="^(all|orphaned|referenced|recent)$"),
    q: str = Query("", max_length=200),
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
    return {"summary": summary, "items": items}


@router.delete("/storage/object")
def delete_storage_object(
    request: Request,
    key: str = Query(..., min_length=1, max_length=512),
    force: bool = Query(False),
    user: dict = Depends(require_infra_admin),
):
    """Delete a specific storage object. Refuses referenced objects unless force=true."""
    require_not_demo_mode("Deleting storage objects")
    if force:
        require_recent_reauth(request)
    clean_key = _validate_tenant_key(key)
    def _check_refs(conn_obj: Conn) -> list[str]:
        refs, backup_prefix = _collect_referenced_keys(conn_obj)
        labels = list(refs.get(clean_key, []))
        rel_clean = _strip_tenant_prefix(clean_key)
        if rel_clean.startswith(backup_prefix) or rel_clean.startswith("backups/"):
            labels.append("Offsite backup snapshot")
        if labels and not force:
            raise HTTPException(
                status_code=409,
                detail=f"File is still referenced by: {', '.join(labels[:3])}",
            )
        return labels

    with pool.connection() as conn:
        ref_labels = _check_refs(conn)
    # Re-verify immediately prior to S3 deletion without holding a DB connection across S3 I/O.
    if not force:
        with pool.connection() as conn:
            _check_refs(conn)

    document_storage().remove_object(document_bucket(), clean_key)
    record_audit(
        user["username"],
        "backup.storage_delete",
        "storage_object",
        clean_key,
        f"Deleted storage object {clean_key}" + (" (forced)" if ref_labels else ""),
    )
    return {"deleted": True, "key": clean_key, "was_referenced": bool(ref_labels)}


class PurgeOrphansIn(BaseModel):
    grace_hours: int = Field(24, ge=0, le=720)
    dry_run: bool = False


@router.post("/storage/purge-orphans")
def purge_orphaned_storage(
    body: PurgeOrphansIn,
    request: Request,
    user: dict = Depends(require_infra_admin),
):
    """Preview or delete all unreferenced storage objects older than grace_hours."""
    require_not_demo_mode("Purging orphaned storage")
    if not body.dry_run and body.grace_hours < 1:
        raise HTTPException(status_code=400, detail="grace_hours must be at least 1 when dry_run is false")
    if not body.dry_run:
        require_recent_reauth(request)
    _, items = _scan_storage(body.grace_hours)
    orphans = [it for it in items if it["status"] == "orphaned"]
    total_bytes = sum(it["size_bytes"] for it in orphans)

    if body.dry_run:
        return {
            "dry_run": True,
            "count": len(orphans),
            "total_bytes": total_bytes,
            "keys": [it["key"] for it in orphans],
        }

    client = document_storage()
    bucket = document_bucket()
    deleted_count = 0
    freed_bytes = 0
    failed_count = 0
    for it in orphans:
        try:
            client.remove_object(bucket, it["key"])
            deleted_count += 1
            freed_bytes += it["size_bytes"]
        except Exception:
            failed_count += 1
            logger.warning("Failed purging orphaned object %s", it["key"], exc_info=True)

    record_audit(
        user["username"],
        "backup.storage_purge",
        "storage_object",
        "orphans",
        f"Purged {deleted_count} orphaned storage object(s) ({freed_bytes} bytes, grace={body.grace_hours}h)",
    )
    return {
        "dry_run": False,
        "deleted_count": deleted_count,
        "freed_bytes": freed_bytes,
        "failed_count": failed_count,
    }
