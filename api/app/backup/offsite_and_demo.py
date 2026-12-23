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

import logging
import os
import re
from datetime import datetime, timedelta, UTC

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from ..civic_time import CITY_TODAY_SQL
from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import is_demo_mode, require_infra_admin, require_not_demo_mode, require_permission, require_recent_reauth
from ..crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..integrations import _load_email_state
from ..storage import BotoS3StorageClient
from ..tenancy import get_current_tenant_slug, strip_tenant_prefix

logger = logging.getLogger(__name__)


from .archive import (
    _DEFAULT_BACKUP_POLICY,
    _SLUG_RE,
    _build_backup_zip,
    _load_backup_status,
    _record_backup_warning,
    _restore_problems,
)

router = APIRouter()

def _load_backup_policy(conn) -> tuple[dict, str]:
    row = conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
    ).fetchone()
    cfg = dict(_DEFAULT_BACKUP_POLICY)
    secret = ""
    if row:
        cfg["enabled"] = bool(row[0])
        secret = decrypt_secret((row[1] or "").strip())
        if isinstance(row[2], dict):
            cfg.update(row[2])
    cfg["has_s3_secret"] = bool(secret)
    return cfg, secret


def _resolve_s3_endpoint_target(raw_endpoint: str, *, require_https: bool = False) -> tuple[str, str | None]:  # noqa: C901, PLR0912
    s3_ep = (raw_endpoint or "").strip()
    if not s3_ep:
        return "", None
    allow_private = os.environ.get("ALLOW_PRIVATE_S3_ENDPOINT", "").strip().lower() in ("1", "true", "yes")
    if allow_private:
        import ipaddress
        import socket
        from urllib.parse import urlparse

        ep_parsed = urlparse(s3_ep if "://" in s3_ep else f"https://{s3_ep}")
        if ep_parsed.username is not None or ep_parsed.password is not None:
            raise ValueError("S3 endpoint must not contain embedded credentials")
        ep_host = (ep_parsed.hostname or "").strip().lower()
        if not ep_host or ep_host in ("localhost", "localhost.localdomain", "metadata.google.internal") or ep_host.endswith(".localhost"):
            raise ValueError("S3 endpoint cannot target localhost or metadata hosts")
        pinned_ip: str | None = None
        try:
            ip = ipaddress.ip_address(ep_host)
            if getattr(ip, "ipv4_mapped", None):
                ip = ip.ipv4_mapped
            if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                raise ValueError("S3 endpoint cannot target loopback or link-local IPs")
            pinned_ip = str(ip)
        except ValueError as exc:
            if "cannot target" in str(exc):
                raise
            try:
                infos = socket.getaddrinfo(ep_host, None, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError(f"Could not resolve S3 endpoint host: {ep_host}") from exc
            for info in infos:
                try:
                    rip = ipaddress.ip_address(info[4][0])
                    if getattr(rip, "ipv4_mapped", None):
                        rip = rip.ipv4_mapped
                    if rip.is_loopback or rip.is_link_local or rip.is_multicast or rip.is_unspecified:
                        raise ValueError("S3 endpoint resolves to a loopback or link-local IP")
                    if pinned_ip is None:
                        pinned_ip = str(rip)
                except ValueError as iexc:
                    if "resolves to" in str(iexc):
                        raise
                    continue
        return s3_ep, pinned_ip
    if require_https and s3_ep.lower().startswith("http://"):
        raise ValueError("Public S3 endpoints must use HTTPS (set ALLOW_PRIVATE_S3_ENDPOINT=true for local HTTP)")
    from ..external_search import _validate_and_resolve_public_url
    orig_ep = s3_ep
    if "://" not in s3_ep:
        s3_ep = f"https://{s3_ep}"
    _, pinned_ip = _validate_and_resolve_public_url(s3_ep, resolve_dns=True)
    return orig_ep, pinned_ip


def _validate_s3_endpoint(raw_endpoint: str, *, require_https: bool = False) -> str:
    ep, _ = _resolve_s3_endpoint_target(raw_endpoint, require_https=require_https)
    return ep


_S3_BUCKET_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,61}[a-zA-Z0-9]$")


def _validate_s3_bucket(raw_bucket: str) -> str:
    clean = (raw_bucket or "").strip()
    if not clean:
        return ""
    if (
        "/" in clean
        or "\\" in clean
        or ".." in clean
        or any(ord(c) < 32 or c == "\x7f" for c in clean)
        or not _S3_BUCKET_RE.match(clean)
    ):
        raise ValueError("Invalid S3 bucket name")
    return clean


def _validate_s3_prefix(raw_prefix: str) -> str:
    raw = raw_prefix or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw) or "\\" in raw:
        raise ValueError("Invalid S3 prefix")
    clean = raw.strip().lstrip("/")
    if any(part in (".", "..") for part in clean.split("/") if part):
        raise ValueError("Invalid S3 prefix")
    return clean or "backups/"


def _get_offsite_s3_client(cfg: dict, secret: str) -> tuple[object, str, str]:
    prefix = _validate_s3_prefix(cfg.get("s3_prefix") or "backups/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    tenant = get_current_tenant_slug() or "default"
    full_prefix = f"{prefix}{tenant}/"
    target_type = (cfg.get("target_type") or "local_s3").strip()
    if target_type == "s3_compatible":
        endpoint = (cfg.get("s3_endpoint") or "").strip()
        if not endpoint:
            raise ValueError("S3-compatible offsite backups require a non-empty s3_endpoint")
        raw_bucket = (cfg.get("s3_bucket") or "").strip()
        bucket = _validate_s3_bucket(raw_bucket) if raw_bucket else _bucket()
        allow_private = os.environ.get("ALLOW_PRIVATE_S3_ENDPOINT", "").strip().lower() in ("1", "true", "yes")
        secure = bool(cfg.get("s3_secure", True))
        if not secure and not allow_private:
            raise ValueError("Public S3-compatible backups require TLS (s3_secure=true)")
        validated_ep, pinned_ip = _resolve_s3_endpoint_target(endpoint, require_https=not allow_private)
        client = BotoS3StorageClient(
            validated_ep,
            access_key=(cfg.get("s3_access_key") or "").strip(),
            secret_key=secret,
            secure=secure,
            assume_bucket_exists=True,
            pinned_ip=pinned_ip,
        )
        return client, bucket, full_prefix
    return _storage(), _bucket(), full_prefix


class BackupPolicyIn(BaseModel):
    enabled: bool = False
    schedule_frequency: str = Field("daily", max_length=32)
    target_type: str = Field("local_s3", max_length=32)
    s3_endpoint: str = Field("", max_length=2048)
    s3_bucket: str = Field("", max_length=255)
    s3_prefix: str = Field("backups/", max_length=512)
    s3_access_key: str = Field("", max_length=256)
    s3_secret_key: str | None = Field(None, max_length=512)
    s3_secure: bool = True
    retain_backups_count: int = Field(default=30, ge=1, le=3650)
    retention_enabled: bool = False
    retention_complaints_years: int = Field(default=0, ge=0, le=100)
    retention_foia_years: int = Field(default=0, ge=0, le=100)
    retention_audit_years: int = Field(default=0, ge=0, le=100)


@router.get("/policy")
def get_backup_policy(_: dict = Depends(require_infra_admin)):
    with pool.connection() as conn:
        cfg, secret = _load_backup_policy(conn)
    snapshots: list[dict] = []
    try:
        client, bucket, full_prefix = _get_offsite_s3_client(cfg, secret)
        if client.bucket_exists(bucket):
            objs = sorted(
                client.list_objects(bucket, prefix=full_prefix, recursive=True),
                key=lambda o: o.last_modified or datetime.min.replace(tzinfo=UTC),
                reverse=True,
            )
            for o in objs[:25]:
                snapshots.append({
                    "object_key": o.object_name,
                    "size_bytes": o.size,
                    "last_modified": o.last_modified.isoformat() if o.last_modified else None,
                })
    except Exception:
        logger.warning("Failed listing offsite backup snapshots", exc_info=True)
    return {"policy": cfg, "snapshots": snapshots}


@router.get("/snapshots/download")
def download_offsite_snapshot(
    key: str = Query(..., min_length=1, max_length=512),
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    """Download an offsite backup snapshot .zip by object key."""
    require_not_demo_mode("Downloading offsite backup snapshots")
    if any(ord(c) < 32 or c == "\x7f" for c in key) or "\\" in key or ".." in key.strip().split("/"):
        raise HTTPException(status_code=400, detail="Invalid snapshot key")
    with pool.connection() as conn:
        cfg, secret = _load_backup_policy(conn)
    client, bucket, full_prefix = _get_offsite_s3_client(cfg, secret)
    clean_key = key.strip().lstrip("/")
    stripped_key = strip_tenant_prefix(clean_key)
    if (
        (not clean_key.startswith(full_prefix) and not stripped_key.startswith(full_prefix))
        or not clean_key.lower().endswith(".zip")
    ):
        raise HTTPException(status_code=400, detail="Invalid snapshot key")
    try:
        obj = client.get_object(bucket, clean_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Snapshot not found") from exc
    filename = _SLUG_RE.sub("_", os.path.basename(clean_key)) or "dockethall_backup.zip"
    record_audit(user["username"], "backup.download_snapshot", "backup", clean_key, f"Downloaded {clean_key}")

    def _iter_chunks():
        try:
            yield from obj.stream(64 * 1024)
        finally:
            obj.close()
            obj.release_conn()

    return StreamingResponse(
        _iter_chunks(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.put("/policy")
def update_backup_policy(
    body: BackupPolicyIn,
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying offsite backup policy")
    # Only fields that were sent change; validation then runs on the merged result.
    sent = body.model_fields_set
    with pool.connection() as conn:
        saved, _ = _load_backup_policy(conn)
    body = BackupPolicyIn(**{
        **{k: v for k, v in saved.items() if k in BackupPolicyIn.model_fields and v is not None},
        **body.model_dump(include=sent),
    })
    freq = body.schedule_frequency if body.schedule_frequency in ("daily", "weekly") else "daily"
    ttype = body.target_type if body.target_type in ("local_s3", "s3_compatible") else "local_s3"
    s3_ep = body.s3_endpoint.strip()
    allow_private = os.environ.get("ALLOW_PRIVATE_S3_ENDPOINT", "").strip().lower() in ("1", "true", "yes")
    if ttype == "s3_compatible" and not body.s3_secure and not allow_private:
        raise HTTPException(status_code=400, detail="Public S3-compatible backups require TLS (s3_secure=true)")
    if s3_ep and sent & {"target_type", "s3_endpoint", "s3_secure"}:
        try:
            _validate_s3_endpoint(s3_ep, require_https=not allow_private)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        clean_bucket = _validate_s3_bucket(body.s3_bucket)
        clean_prefix = _validate_s3_prefix(body.s3_prefix)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with pool.connection() as conn:
        cur_cfg, cur_secret = _load_backup_policy(conn)
        next_secret = body.s3_secret_key.strip() if body.s3_secret_key is not None and body.s3_secret_key.strip() else cur_secret
        next_cfg = {
            **cur_cfg,
            "enabled": bool(body.enabled),
            "schedule_frequency": freq,
            "target_type": ttype,
            "s3_endpoint": body.s3_endpoint.strip(),
            "s3_bucket": clean_bucket,
            "s3_prefix": clean_prefix,
            "s3_access_key": body.s3_access_key.strip(),
            "s3_secure": bool(body.s3_secure),
            "retain_backups_count": body.retain_backups_count,
            "retention_enabled": bool(body.retention_enabled),
            "retention_complaints_years": body.retention_complaints_years,
            "retention_foia_years": body.retention_foia_years,
            "retention_audit_years": body.retention_audit_years,
        }
        next_cfg.pop("has_s3_secret", None)
        conn.execute(
            "INSERT INTO core_integrations (provider, enabled, api_key, config, updated_by, updated_at) "
            "VALUES ('offsite_backup_policy', %s, %s, %s, %s, now()) "
            "ON CONFLICT (provider) DO UPDATE SET "
            "enabled = EXCLUDED.enabled, api_key = EXCLUDED.api_key, config = EXCLUDED.config, "
            "updated_by = EXCLUDED.updated_by, updated_at = now()",
            (bool(next_cfg["enabled"]), encrypt_secret(next_secret), Jsonb(next_cfg), user["username"]),
        )
        saved_cfg, _ = _load_backup_policy(conn)
    record_audit(user["username"], "backup.update_policy", "backup_policy", "offsite_backup_policy", f"Scheduled={saved_cfg['enabled']}, retention={saved_cfg['retention_enabled']}")
    return {"policy": saved_cfg}


_SCHEDULED_BACKUP_RE = re.compile(r"dockethall_backup_\d{8}_\d{6}\.zip")


def run_scheduled_offsite_backup(actor_username: str = "system", force: bool = False) -> dict:  # noqa: C901, PLR0912, PLR0915
    if is_demo_mode():
        return {"ran": False, "reason": "demo_mode"}
    with pool.connection() as conn:
        cfg, secret = _load_backup_policy(conn)
    if not force and not cfg.get("enabled"):
        return {"ran": False, "reason": "disabled"}
    if not force and cfg.get("last_offsite_backup_at"):
        try:
            last_dt = datetime.fromisoformat(cfg["last_offsite_backup_at"])
            min_gap = timedelta(days=6, hours=23) if cfg.get("schedule_frequency") == "weekly" else timedelta(hours=23)
            if datetime.now(UTC) - last_dt < min_gap:
                return {"ran": False, "reason": "not_due"}
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

    # Exclude user password hashes from unencrypted offsite zip snapshots
    if (cfg.get("target_type") or "s3_compatible") == "s3_compatible" and (
        not (cfg.get("s3_bucket") or "").strip() or not (cfg.get("s3_access_key") or "").strip() or not (secret or "").strip()
    ):
        err_msg = "Offsite backup is not configured (missing S3 bucket or credentials)."
        _record_offsite_error(conn_or_none=None, actor_username=actor_username, error_msg=err_msg)
        raise HTTPException(status_code=400, detail=err_msg)

    tmp_path = ""
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    try:
        tmp_path = _build_backup_zip(include_users=False, exported_by=actor_username)
        problems = _restore_problems(tmp_path)
        client, bucket, full_prefix = _get_offsite_s3_client(cfg, secret)
        if not client.bucket_exists(bucket):
            try:
                client.make_bucket(bucket)
            except Exception as exc:
                # Object-scoped IAM keys (e.g. GCS objectAdmin) may lack HeadBucket/CreateBucket
                # even when the bucket already exists; let put_object verify write access.
                if "AccessDenied" not in str(exc) and "Forbidden" not in str(exc):
                    raise
        obj_key = f"{full_prefix}dockethall_backup_{stamp}.zip"
        size_bytes = os.path.getsize(tmp_path)
        with open(tmp_path, "rb") as fh:
            client.put_object(bucket, obj_key, fh, length=size_bytes, content_type="application/zip")

        keep = max(1, int(cfg.get("retain_backups_count") or 30))
        # Only backups made here: anything else someone keeps in this folder is not ours to delete.
        objs = sorted(
            (
                o for o in client.list_objects(bucket, prefix=full_prefix, recursive=True)
                if _SCHEDULED_BACKUP_RE.fullmatch(o.object_name.removeprefix(full_prefix))
            ),
            key=lambda o: o.object_name,  # the name holds the time it was made
            reverse=True,
        )
        pruned = 0
        for old_obj in objs[keep:]:
            client.remove_object(bucket, old_obj.object_name)
            pruned += 1
    except Exception as exc:
        err_code = ""
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            err_code = (resp.get("Error") or {}).get("Code") or ""
        safe_msg = f"Offsite backup failed ({err_code}); check server logs." if err_code else "Offsite backup failed; check server logs."
        _record_offsite_error(conn_or_none=None, actor_username=actor_username, error_msg=safe_msg)
        raise
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

    now_iso = datetime.now(UTC).isoformat()
    with pool.connection() as conn:
        conn.execute("UPDATE agenda_preferences SET last_backup_at = now() WHERE id = 1")
        cur_cfg, cur_secret = _load_backup_policy(conn)
        cur_cfg.pop("has_s3_secret", None)
        cur_cfg.pop("last_offsite_error", None)
        cur_cfg.pop("last_offsite_error_at", None)
        cur_cfg["last_offsite_backup_at"] = now_iso
        cur_cfg["last_offsite_key"] = obj_key
        conn.execute(
            "INSERT INTO core_integrations (provider, enabled, api_key, config, updated_by, updated_at) "
            "VALUES ('offsite_backup_policy', %s, %s, %s, %s, now()) "
            "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config, updated_at = now()",
            (bool(cur_cfg.get("enabled")), encrypt_secret(cur_secret), Jsonb(cur_cfg), actor_username),
        )
        _record_backup_warning(conn, problems)
    return {
        "ran": True,
        "object_key": obj_key,
        "size_bytes": size_bytes,
        "pruned_snapshots": pruned,
        "warning": " ".join(problems),
    }


def _record_offsite_error(*, conn_or_none=None, actor_username: str = "system", error_msg: str = "") -> None:  # noqa: ARG001
    try:
        with pool.connection() as conn:
            cur_cfg, cur_secret = _load_backup_policy(conn)
            cur_cfg.pop("has_s3_secret", None)
            cur_cfg["last_offsite_error"] = (error_msg or "Offsite backup failed")[:500]
            cur_cfg["last_offsite_error_at"] = datetime.now(UTC).isoformat()
            conn.execute(
                "INSERT INTO core_integrations (provider, enabled, api_key, config, updated_by, updated_at) "
                "VALUES ('offsite_backup_policy', %s, %s, %s, %s, now()) "
                "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config, updated_at = now()",
                (bool(cur_cfg.get("enabled")), encrypt_secret(cur_secret), Jsonb(cur_cfg), actor_username),
            )
    except Exception:
        logger.warning("Failed to persist offsite backup error", exc_info=True)


def run_retention_policies(actor_username: str = "system", force: bool = False) -> dict:
    if is_demo_mode():
        return {"ran": False, "reason": "demo_mode"}
    with pool.connection() as conn, conn.transaction():
        cfg, secret = _load_backup_policy(conn)
        if not force and not cfg.get("retention_enabled"):
            return {"ran": False, "reason": "disabled"}

        def _table_ok(name: str) -> bool:
            r = conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()
            return bool(r and r[0])

        c_pruned = 0
        f_pruned = 0
        a_pruned = 0
        keys_to_remove: list[str] = []

        c_yrs = int(cfg.get("retention_complaints_years") or 0)
        if c_yrs > 0 and _table_ok("complaints"):
            conn.execute(
                "SELECT id FROM complaints "
                "WHERE status IN ('resolved', 'dismissed') "
                "AND updated_at < now() - make_interval(years => %s) "
                "FOR UPDATE",
                (c_yrs,),
            ).fetchall()
            if _table_ok("complaint_documents"):
                keys_to_remove.extend(
                    r[0]
                    for r in conn.execute(
                        "SELECT cd.object_key "
                        "FROM complaint_documents cd "
                        "JOIN complaints c ON c.id = cd.complaint_id "
                        "WHERE c.status IN ('resolved', 'dismissed') "
                        "AND c.updated_at < now() - make_interval(years => %s) "
                        "AND cd.object_key <> '' "
                        "FOR UPDATE OF cd",
                        (c_yrs,),
                    ).fetchall()
                )
            res = conn.execute(
                "DELETE FROM complaints "
                "WHERE status IN ('resolved', 'dismissed') "
                "AND updated_at < now() - make_interval(years => %s)",
                (c_yrs,),
            )
            c_pruned = res.rowcount or 0

        f_yrs = int(cfg.get("retention_foia_years") or 0)
        if f_yrs > 0 and _table_ok("public_records_requests"):
            rows = conn.execute(
                "DELETE FROM public_records_requests "
                "WHERE status IN ('fulfilled', 'closed', 'denied') "
                "AND updated_at < now() - make_interval(years => %s) "
                "RETURNING fulfillment_object_key",
                (f_yrs,),
            ).fetchall()
            f_pruned = len(rows)
            keys_to_remove.extend(r[0] for r in rows if r[0])

        a_yrs = int(cfg.get("retention_audit_years") or 0)
        if a_yrs > 0 and _table_ok("core_audit_log"):
            res = conn.execute(
                "DELETE FROM core_audit_log WHERE created_at < now() - make_interval(years => %s)",
                (a_yrs,),
            )
            a_pruned = res.rowcount or 0

        cfg.pop("has_s3_secret", None)
        cfg["last_retention_run_at"] = datetime.now(UTC).isoformat()
        conn.execute(
            "INSERT INTO core_integrations (provider, enabled, api_key, config, updated_by, updated_at) "
            "VALUES ('offsite_backup_policy', %s, %s, %s, %s, now()) "
            "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config, updated_at = now()",
            (bool(cfg.get("enabled")), encrypt_secret(secret), Jsonb(cfg), actor_username),
        )
    if keys_to_remove:
        _remove_storage_objects(keys_to_remove)
    return {
        "ran": True,
        "complaints_pruned": c_pruned,
        "foia_pruned": f_pruned,
        "audit_pruned": a_pruned,
    }


@router.post("/run-offsite")
def trigger_offsite_backup(
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Running offsite backups")
    try:
        res = run_scheduled_offsite_backup(actor_username=user["username"], force=True)
    except HTTPException:
        raise
    except Exception as exc:
        logging.getLogger(__name__).exception("Offsite backup failed")
        err_code = ""
        resp = getattr(exc, "response", None)
        if isinstance(resp, dict):
            err_code = (resp.get("Error") or {}).get("Code") or ""
        hint = f" ({err_code})" if err_code else ""
        raise HTTPException(
            status_code=502,
            detail=f"Offsite backup failed{hint}; check bucket name, credentials, and API logs.",
        ) from exc
    record_audit(user["username"], "backup.run_offsite", "backup", str(res.get("object_key") or ""), f"Uploaded {res.get('object_key')}")
    return res


@router.post("/run-retention")
def trigger_retention_policies(
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Running retention pruning")
    res = run_retention_policies(actor_username=user["username"], force=True)
    record_audit(
        user["username"],
        "backup.run_retention",
        "backup_policy",
        "",
        f"Pruned complaints={res['complaints_pruned']}, foia={res['foia_pruned']}, audit={res['audit_pruned']}",
    )
    return res


@router.get("/readiness")
def get_launch_readiness(_: dict = Depends(require_permission("settings.manage"))):
    """Return live city launch & onboarding readiness checks."""
    from .. import agendas

    branding = agendas.get_preferences_branding() or {}
    city_title_set = bool((branding.get("city_title") or "").strip())
    logo_set = bool(branding.get("has_city_logo"))

    with pool.connection() as conn:
        admin_row = conn.execute("SELECT is_default_password FROM users WHERE username = 'admin'").fetchone()
        default_pw = bool(admin_row and admin_row[0])
        smtp_configured = _load_email_state(conn)["configured"]
        policy, _ = _load_backup_policy(conn)
        backup_configured = bool(policy.get("enabled") or _load_backup_status(conn)["reminder_days"] > 0)

        def _count(sql: str) -> int:
            try:
                with conn.transaction():
                    return int(conn.execute(sql).fetchone()[0] or 0)
            except Exception:
                return 0

        counts = {
            "agendas": _count("SELECT COUNT(*) FROM agendas"),
            "code_chapters": _count("SELECT COUNT(*) FROM code_chapters"),
            "blog_posts": _count("SELECT COUNT(*) FROM blog_posts"),
            "permit_types": _count("SELECT COUNT(*) FROM permit_types"),
        }

    return {
        "checks": [
            {
                "id": "branding",
                "label": "City Title & Seal Configured",
                "done": city_title_set and logo_set,
                "route": "/app/preferences-general",
            },
            {
                "id": "password",
                "label": "Default Admin Password Changed",
                "done": not default_pw,
                "route": "/app/my-account",
            },
            {
                "id": "smtp",
                "label": "Outgoing SMTP Email Configured",
                "done": smtp_configured,
                "route": "/app/integrations",
            },
            {
                "id": "backup",
                "label": "Backup Reminder or Offsite S3 Schedule Set",
                "done": backup_configured,
                "route": "/app/preferences-backup",
            },
            {
                "id": "content",
                "label": "Public Content Ready (Agenda, Code, Blog, or Permits)",
                "done": sum(counts.values()) > 0,
                "route": "/app/preferences-backup",
            },
        ],
        "counts": counts,
    }


@router.post("/seed-demo")
def seed_demo_city_data(user: dict = Depends(require_permission("settings.manage"))):
    """Idempotently populate realistic sample city data for evaluation and onboarding."""
    require_not_demo_mode("Seeding demo city data")
    created = {"agendas": 0, "code_chapters": 0, "blog_posts": 0, "bills": 0}
    with pool.connection() as conn:
        try:
            with conn.transaction():
                ag_cnt = conn.execute("SELECT COUNT(*) FROM agendas").fetchone()[0]
                if ag_cnt == 0:
                    ag = conn.execute(
                        "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, finalized_at, created_by) "
                        "VALUES (%s, %s, " + CITY_TODAY_SQL + " + 7, '18:30', 'Finalized Agendas', now(), %s) RETURNING id",
                        ("Regular City Council Meeting (Sample)", "City Council", user["username"]),
                    ).fetchone()
                    for pos, sec, ttl, pres, mot, fisc in [
                        (1, "Call to Order", "Call to Order & Roll Call", "Mayor", "", ""),
                        (2, "New Business", "Ordinance 2026-01: Water & Sewer Utility Rate Schedule", "Public Works Director", "Move to adopt Ordinance 2026-01.", "$18,500 projected annual utility fund revenue"),
                        (3, "New Business", "Approve 2026 Street Sealcoat Contract", "City Engineer", "Move to award contract to low bidder.", "$42,000 Street Improvement Fund"),
                    ]:
                        conn.execute(
                            "INSERT INTO agenda_items (agenda_id, position, section, title, presenter, recommended_motion, fiscal_impact) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                            (ag[0], pos, sec, ttl, pres, mot, fisc),
                        )
                    created["agendas"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                ch_cnt = conn.execute("SELECT COUNT(*) FROM code_chapters").fetchone()[0]
                if ch_cnt == 0:
                    ch = conn.execute(
                        "INSERT INTO code_chapters (code_prefix, title, description, sort_order, is_published) "
                        "VALUES ('100', 'General Provisions', 'Definitions, rules of construction, and general penalties.', 1, TRUE) RETURNING id"
                    ).fetchone()
                    conn.execute(
                        "INSERT INTO code_sections (chapter_id, section_number, title, body, sort_order, is_published) "
                        "VALUES (%s, '100.010', 'Definitions and Rules of Construction', %s, 1, TRUE)",
                        (ch[0], "Unless the context otherwise requires, 'City' means the Municipality and 'Code' means this Municipal Code of Ordinances."),
                    )
                    created["code_chapters"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                post_cnt = conn.execute("SELECT COUNT(*) FROM blog_posts").fetchone()[0]
                if post_cnt == 0:
                    cat = conn.execute(
                        "INSERT INTO blog_categories (slug, name, description, is_public) "
                        "VALUES ('city-updates', 'City Updates', 'Official news and community announcements.', TRUE) "
                        "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name RETURNING id"
                    ).fetchone()
                    conn.execute(
                        "INSERT INTO blog_posts (category_id, slug, title, lead_in, body, author_name, is_featured, is_published, created_by) "
                        "VALUES (%s, 'welcome-to-our-city-portal', 'Welcome to Our Online City Portal', "
                        "'Browse meeting agendas, apply for permits, pay utility bills, and submit 311 requests online.', "
                        "'Residents and businesses can now access city agendas, municipal code, public records, and permit applications 24/7.', "
                        "%s, TRUE, TRUE, %s) ON CONFLICT (slug) DO NOTHING",
                        (cat[0], user["username"], user["username"]),
                    )
                    created["blog_posts"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

        try:
            with conn.transaction():
                bill_cnt = conn.execute("SELECT COUNT(*) FROM municipal_bills").fetchone()[0]
                if bill_cnt == 0:
                    conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, service_address, description, amount_due, due_date, gl_account_code, created_by) "
                        "VALUES ('UTIL-DEMO-01', 'utility', 'ACCT-DEMO-100', 'Sample Resident', '100 Main St', "
                        "'Quarterly Water & Sewer Statement (Sample)', '$68.50', to_char(" + CITY_TODAY_SQL + " + 15, 'YYYY-MM-DD'), '601-43200', %s) "
                        "ON CONFLICT (reference_number) DO NOTHING",
                        (user["username"],),
                    )
                    created["bills"] = 1
        except Exception:
            logger.warning("Demo seed step failed", exc_info=True)

    record_audit(user["username"], "backup.seed_demo", "system", "", f"Seeded demo data: {created}")
    return {"seeded": created}
