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

"""Offsite S3 snapshots, backup policy and retention."""
import logging
import os
import re
from datetime import datetime, timedelta, UTC
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Jsonb

from ..text.stand_ins import SYSTEM
from ..env import settings as env_settings
from ..audit import record_audit, record_event
from ..integrations.queries import save_provider
from ..site_settings.queries import record_backup_time
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_infra_admin, require_recent_reauth
from ..credentials.crypto import decrypt_secret, encrypt_secret
from ..db import pool
from ..credentials.saved_secrets import ask_to_replace_secrets
from ..storage import BotoS3StorageClient, document_bucket, document_storage, remove_storage_objects, TenantStorage
from ..tenancy import get_current_tenant_slug, strip_tenant_prefix
from .s3_endpoint import resolve_s3_endpoint_target
from .export import build_backup_zip, record_backup_warning, restore_problems
from . import encrypted
from ..registry.notification_items import ActionItem
from ..db.rows import Conn
from .old_records import ask_to_delete_old_records, delete_old_records, deletes_more
from .answers import BackupPolicyPageOut, OffsiteRunOut, RetentionRunOut, SavedBackupPolicyOut

logger = logging.getLogger(__name__)
router = APIRouter()

_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")

_DEFAULT_BACKUP_POLICY = {
    "enabled": False,
    "schedule_frequency": "daily",
    "target_type": "local_s3",
    "s3_endpoint": "",
    "s3_bucket": "",
    "s3_prefix": "backups/",
    "s3_access_key": "",
    "s3_secure": True,
    "encrypt_archives": True,
    "retain_backups_count": 30,
    "retention_enabled": False,
    "retention_complaints_years": 0,
    "retention_foia_years": 0,
    "retention_audit_years": 0,
    "last_offsite_backup_at": None,
    "last_offsite_key": "",
    "last_retention_run_at": None,
}


def load_backup_policy(conn: Conn) -> tuple[dict, str]:
    row = conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
    ).fetchone()
    cfg = dict(_DEFAULT_BACKUP_POLICY)
    secret = ""
    if row:
        cfg["enabled"] = bool(row["enabled"])
        secret = decrypt_secret((row["api_key"] or "").strip())
        saved = row["config"] if isinstance(row["config"], dict) else {}
        # Settings from before copies could be encrypted: they go on as they were, rather than fail for want of a password.
        cfg |= {"encrypt_archives": False, **saved}
    cfg["has_s3_secret"] = bool(secret)
    return cfg, secret


def _shown(cfg: dict) -> dict:
    """The policy as the screen gets it: the archive password never leaves the server."""
    shown = {k: v for k, v in cfg.items() if k != "archive_password"}
    return {**shown, "has_archive_password": bool(cfg.get("archive_password"))}


def _validate_s3_endpoint(raw_endpoint: str, *, require_https: bool = False) -> str:
    ep, _ = resolve_s3_endpoint_target(raw_endpoint, require_https=require_https)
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


def _get_offsite_s3_client(cfg: dict, secret: str) -> tuple[BotoS3StorageClient | TenantStorage, str, str]:
    prefix = _validate_s3_prefix(cfg.get("s3_prefix") or "backups/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    tenant = get_current_tenant_slug()
    full_prefix = f"{prefix}{tenant}/"
    target_type = (cfg.get("target_type") or "local_s3").strip()
    if target_type == "s3_compatible":
        endpoint = (cfg.get("s3_endpoint") or "").strip()
        if not endpoint:
            raise ValueError("S3-compatible offsite backups require a non-empty s3_endpoint")
        raw_bucket = (cfg.get("s3_bucket") or "").strip()
        bucket = _validate_s3_bucket(raw_bucket) if raw_bucket else document_bucket()
        allow_private = env_settings.allow_private_s3_endpoint
        secure = bool(cfg.get("s3_secure", True))
        if not secure and not allow_private:
            raise ValueError("Public S3-compatible backups require TLS (s3_secure=true)")
        validated_ep, pinned_ip = resolve_s3_endpoint_target(endpoint, require_https=not allow_private)
        client = BotoS3StorageClient(
            validated_ep,
            access_key=(cfg.get("s3_access_key") or "").strip(),
            secret_key=secret,
            secure=secure,
            assume_bucket_exists=True,
            pinned_ip=pinned_ip,
        )
        return client, bucket, full_prefix
    return document_storage(), document_bucket(), full_prefix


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
    encrypt_archives: bool = True
    archive_password: str | None = Field(None, max_length=256)
    retain_backups_count: int = Field(default=30, ge=1, le=3650)
    retention_enabled: bool = False
    retention_complaints_years: int = Field(default=0, ge=0, le=100)
    retention_foia_years: int = Field(default=0, ge=0, le=100)
    retention_audit_years: int = Field(default=0, ge=0, le=100)


@router.get("/policy", response_model=BackupPolicyPageOut, response_model_exclude_unset=True)
def get_backup_policy(_: dict = Depends(require_infra_admin)):
    with pool.connection() as conn:
        cfg, secret = load_backup_policy(conn)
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
    return {"policy": _shown(cfg), "snapshots": snapshots}


@router.get("/snapshots/download", response_class=Response)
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
        cfg, secret = load_backup_policy(conn)
    client, bucket, full_prefix = _get_offsite_s3_client(cfg, secret)
    clean_key = key.strip().lstrip("/")
    stripped_key = strip_tenant_prefix(clean_key)
    if (
        (not clean_key.startswith(full_prefix) and not stripped_key.startswith(full_prefix))
        or not clean_key.lower().endswith((".zip", f".zip{encrypted.SUFFIX}"))
    ):
        raise HTTPException(status_code=400, detail="Invalid snapshot key")
    try:
        obj = client.get_object(bucket, clean_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Snapshot not found") from exc
    filename = _SLUG_RE.sub("_", os.path.basename(clean_key)) or "dockethall_backup.zip"
    record_event(user["username"], "backup.download_snapshot", "backup", clean_key, f"Downloaded {clean_key}")

    def _iter_chunks():
        try:
            yield from obj.stream(64 * 1024)
        finally:
            obj.close()
            obj.release_conn()

    return StreamingResponse(
        _iter_chunks(),
        media_type="application/zip" if clean_key.lower().endswith(".zip") else "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.put("/policy", response_model=SavedBackupPolicyOut, response_model_exclude_unset=True)
def update_backup_policy(
    body: BackupPolicyIn,
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Modifying offsite backup policy")
    # Only fields that were sent change; validation then runs on the merged result.
    sent = body.model_fields_set
    with pool.connection() as conn:
        saved, _ = load_backup_policy(conn)
    body = BackupPolicyIn(**{
        **{k: v for k, v in _shown(saved).items() if k in BackupPolicyIn.model_fields and v is not None},
        **body.model_dump(include=sent),
    })
    freq = body.schedule_frequency if body.schedule_frequency in ("daily", "weekly") else "daily"
    ttype = body.target_type if body.target_type in ("local_s3", "s3_compatible") else "local_s3"
    s3_ep = body.s3_endpoint.strip()
    allow_private = env_settings.allow_private_s3_endpoint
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
    new_password = (body.archive_password or "").strip()
    if new_password and len(new_password) < _SHORTEST_ARCHIVE_PASSWORD:
        raise HTTPException(
            status_code=400, detail=f"Archive password must be at least {_SHORTEST_ARCHIVE_PASSWORD} characters"
        )
    with pool.connection() as conn:
        cur_cfg, cur_secret = load_backup_policy(conn)
        archive_password = encrypt_secret(new_password) or cur_cfg.get("archive_password") or ""
        # Other settings, such as how long records are kept, can be saved before anyone has chosen a password.
        if body.encrypt_archives and not archive_password and (body.enabled or "encrypt_archives" in sent):
            raise HTTPException(status_code=400, detail="Enter an archive password to encrypt offsite backups, or turn encryption off")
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
            "encrypt_archives": body.encrypt_archives,
            "archive_password": archive_password if body.encrypt_archives else "",
            "retain_backups_count": body.retain_backups_count,
            "retention_enabled": bool(body.retention_enabled),
            "retention_complaints_years": body.retention_complaints_years,
            "retention_foia_years": body.retention_foia_years,
            "retention_audit_years": body.retention_audit_years,
        }
        next_cfg.pop("has_s3_secret", None)
        if deletes_more(next_cfg, cur_cfg):
            ask_to_delete_old_records(
                conn, next_cfg, "Delete old records automatically?", button="Save and Delete Daily",
                because="From now on, records are deleted every day once they are as old as you chose.",
            )
        old_password, next_password = (decrypt_secret(cfg.get("archive_password")) for cfg in (cur_cfg, next_cfg))
        ask_to_replace_secrets(
            ("offsite storage secret key", cur_secret, next_secret),
            ("archive password", old_password, next_password),
            also=_OLD_ARCHIVES if old_password and old_password != next_password else "",
        )
        save_provider(conn, "offsite_backup_policy", {
            "enabled": bool(next_cfg["enabled"]),
            "api_key": encrypt_secret(next_secret),
            "config": Jsonb(next_cfg),
            "updated_by": user["username"],
        })
        saved_cfg, _ = load_backup_policy(conn)
        record_audit(user["username"], "backup.update_policy", "backup_policy", "offsite_backup_policy", f"Scheduled={saved_cfg['enabled']}, encrypted={saved_cfg['encrypt_archives']}, retention={saved_cfg['retention_enabled']}", conn=conn)
    return {"policy": _shown(saved_cfg)}


def _save_policy_state(conn: Conn, cfg: dict, secret: str, actor_username: str) -> None:
    """Save what a run learned. The switch and the key change only on the settings screen."""
    save_provider(
        conn,
        "offsite_backup_policy",
        {
            "enabled": bool(cfg.get("enabled")),
            "api_key": encrypt_secret(secret),
            "config": Jsonb(cfg),
            "updated_by": actor_username,
        },
        only_when_new=("enabled", "api_key", "updated_by"),
    )


_SCHEDULED_BACKUP_RE = re.compile(r"dockethall_backup_\d{8}_\d{6}\.zip(\.enc)?")
_SHORTEST_ARCHIVE_PASSWORD = 12
_OLD_ARCHIVES = "Encrypted backups that were made until now still open only with the archive password that is saved now."


def _ran_recently(cfg: dict) -> bool:
    if not cfg.get("last_offsite_backup_at"):
        return False
    try:
        last_dt = datetime.fromisoformat(cfg["last_offsite_backup_at"])
        min_gap = timedelta(days=6, hours=23) if cfg.get("schedule_frequency") == "weekly" else timedelta(hours=23)
        return datetime.now(UTC) - last_dt < min_gap
    except Exception:
        logger.warning("Could not read when the last offsite backup ran", exc_info=True)
    return False


def _lacks_s3_settings(cfg: dict, secret: str) -> bool:
    return (cfg.get("target_type") or "s3_compatible") == "s3_compatible" and (
        not (cfg.get("s3_bucket") or "").strip() or not (cfg.get("s3_access_key") or "").strip() or not (secret or "").strip()
    )


def _refuse_offsite_backup(actor_username: str, err_msg: str) -> None:
    _record_offsite_error(actor_username=actor_username, error_msg=err_msg)
    raise HTTPException(status_code=400, detail=err_msg)


def _required_archive_password(cfg: dict, actor_username: str) -> str:
    """The password to encrypt the copy with, or "" when copies are not encrypted."""
    if not cfg.get("encrypt_archives"):
        return ""
    archive_password = decrypt_secret(cfg.get("archive_password"))
    if not archive_password:
        # A restore leaves passwords out. Uploading a readable archive instead would go unnoticed.
        _refuse_offsite_backup(
            actor_username, "Offsite backups are set to be encrypted, but no archive password is saved. Enter it, or turn encryption off."
        )
    return archive_password


def _ensure_offsite_bucket(client, bucket: str) -> None:
    if client.bucket_exists(bucket):
        return
    try:
        client.make_bucket(bucket)
    except Exception as exc:
        # Object-scoped IAM keys (e.g. GCS objectAdmin) may lack HeadBucket/CreateBucket
        # even when the bucket already exists; let put_object verify write access.
        if "AccessDenied" not in str(exc) and "Forbidden" not in str(exc):
            raise


def _prune_snapshots(client, bucket: str, full_prefix: str, cfg: dict) -> int:
    keep = max(1, int(cfg.get("retain_backups_count") or 30))
    # Only backups made here: anything else someone keeps in this folder is not ours to delete.
    objs = sorted(
        (
            o for o in client.list_objects(bucket, prefix=full_prefix, recursive=True)
            # A city's own storage puts tenants/<city>/ before the prefix.
            if _SCHEDULED_BACKUP_RE.fullmatch(name := o.object_name.rsplit("/", 1)[-1]) and o.object_name.endswith(full_prefix + name)
        ),
        key=lambda o: o.object_name,  # the name holds the time it was made
        reverse=True,
    )
    pruned = 0
    for old_obj in objs[keep:]:
        client.remove_object(bucket, old_obj.object_name)
        pruned += 1
    return pruned


def _error_code(exc: Exception) -> str:
    """The code the storage service gave, which is safe to show."""
    resp = getattr(exc, "response", None)
    if isinstance(resp, dict):
        return (resp.get("Error") or {}).get("Code") or ""
    return ""


def _refusal(exc: Exception) -> str:
    """ " (AccessDenied on PutObject)": the storage service's code and what was being done, or "" without a code."""
    code = _error_code(exc)
    step = getattr(exc, "operation_name", "")
    return f" ({code}{f' on {step}' if step else ''})" if code else ""


def _failure_message(exc: Exception, bucket: str) -> str:
    """What to show staff, with what to change when the storage service refused the access key."""
    if _error_code(exc) == "AccessDenied":
        return (
            f"Offsite backup failed{_refusal(exc)}. The saved access key is not allowed to use the bucket{bucket and " " + bucket}: "
            "in your storage service, let the key's account add, list and delete files there."
        )
    return f"Offsite backup failed{_refusal(exc)}; check server logs."


def offsite_failure_items(conn: Conn) -> list[ActionItem]:
    """The action item for the latest offsite backup having failed. A later copy that works clears it."""
    cfg, _ = load_backup_policy(conn)
    if not cfg.get("last_offsite_error"):
        return []
    failed_at = cfg["last_offsite_error_at"]
    return [{
        # Named for the attempt, so that resolving it does not hide the next failure.
        "key": f"backup-offsite-{int(datetime.fromisoformat(failed_at).timestamp())}",
        "category": "backup",
        "badge": "Backup failed",
        "severity": "urgent",
        "title": "The offsite backup is failing",
        "detail": cfg["last_offsite_error"],
        "route": "#preferences-backup/offsite",
        "created_at": failed_at,
    }]


def _upload_snapshot(cfg: dict, secret: str, archive_password: str, actor_username: str) -> tuple[dict, list[str]]:
    """Make an archive, upload it and delete the oldest copies. Returns what was done and what is wrong with it."""
    tmp_path = ""
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    try:
        # Without the accounts' password hashes, as this copy leaves the server.
        tmp_path = build_backup_zip(include_users=False, exported_by=actor_username)
        problems = restore_problems(tmp_path)
        name = f"dockethall_backup_{stamp}.zip"
        if archive_password:
            readable, tmp_path = tmp_path, encrypted.encrypt_file(tmp_path, archive_password)
            os.unlink(readable)
            name += encrypted.SUFFIX
        client, bucket, full_prefix = _get_offsite_s3_client(cfg, secret)
        _ensure_offsite_bucket(client, bucket)
        obj_key = f"{full_prefix}{name}"
        size_bytes = os.path.getsize(tmp_path)
        with open(tmp_path, "rb") as fh:
            client.put_object(bucket, obj_key, fh, length=size_bytes, content_type="application/octet-stream" if archive_password else "application/zip")
        pruned = 0
        try:
            pruned = _prune_snapshots(client, bucket, full_prefix, cfg)
        except Exception as exc:
            # The new copy is stored, so this is not a failed backup: a key may be allowed to add files and not to delete them.
            logger.warning("Could not delete old offsite backups", exc_info=True)
            problems.append(f"The new copy was saved, but older copies could not be deleted{_refusal(exc)}.")
    except Exception as exc:
        safe_msg = _failure_message(exc, str(cfg.get("s3_bucket") or ""))
        _record_offsite_error(actor_username=actor_username, error_msg=safe_msg)
        raise
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
    return {"object_key": obj_key, "size_bytes": size_bytes, "pruned_snapshots": pruned}, problems


def _record_offsite_success(obj_key: str, problems: list[str], actor_username: str) -> None:
    now_iso = datetime.now(UTC).isoformat()
    with pool.connection() as conn:
        record_backup_time(conn)
        cur_cfg, cur_secret = load_backup_policy(conn)
        cur_cfg.pop("has_s3_secret", None)
        cur_cfg.pop("last_offsite_error", None)
        cur_cfg.pop("last_offsite_error_at", None)
        cur_cfg["last_offsite_backup_at"] = now_iso
        cur_cfg["last_offsite_key"] = obj_key
        _save_policy_state(conn, cur_cfg, cur_secret, actor_username)
        record_backup_warning(conn, problems)


def run_scheduled_offsite_backup(actor_username: str = SYSTEM, force: bool = False) -> dict:
    if is_demo_mode():
        return {"ran": False, "reason": "demo_mode"}
    with pool.connection() as conn:
        cfg, secret = load_backup_policy(conn)
    if not force and not cfg.get("enabled"):
        return {"ran": False, "reason": "disabled"}
    if not force and _ran_recently(cfg):
        return {"ran": False, "reason": "not_due"}
    if _lacks_s3_settings(cfg, secret):
        _refuse_offsite_backup(actor_username, "Offsite backup is not configured (missing S3 bucket or credentials).")
    archive_password = _required_archive_password(cfg, actor_username)

    done, problems = _upload_snapshot(cfg, secret, archive_password, actor_username)
    _record_offsite_success(done["object_key"], problems, actor_username)
    return {"ran": True, **done, "warning": " ".join(problems)}


def _record_offsite_error(*, actor_username: str = SYSTEM, error_msg: str = "") -> None:
    try:
        with pool.connection() as conn:
            cur_cfg, cur_secret = load_backup_policy(conn)
            cur_cfg.pop("has_s3_secret", None)
            cur_cfg["last_offsite_error"] = (error_msg or "Offsite backup failed")[:500]
            cur_cfg["last_offsite_error_at"] = datetime.now(UTC).isoformat()
            _save_policy_state(conn, cur_cfg, cur_secret, actor_username)
    except Exception:
        logger.warning("Failed to persist offsite backup error", exc_info=True)


def run_retention_policies(actor_username: str = SYSTEM, force: bool = False, ask: bool = False) -> dict:
    if is_demo_mode():
        return {"ran": False, "reason": "demo_mode"}
    with pool.connection() as conn, conn.transaction():
        cfg, secret = load_backup_policy(conn)
        if not force and not cfg.get("retention_enabled"):
            return {"ran": False, "reason": "disabled"}

        if ask:
            ask_to_delete_old_records(conn, cfg, "Delete old records now?", because="", button="Delete Old Records")
        pruned, keys_to_remove = delete_old_records(conn, cfg)

        cfg.pop("has_s3_secret", None)
        cfg["last_retention_run_at"] = datetime.now(UTC).isoformat()
        _save_policy_state(conn, cfg, secret, actor_username)
        # The daily run says so only when it deleted something.
        if force or any(pruned.values()):
            record_audit(
                actor_username, "backup.run_retention", "backup_policy", "",
                f"Pruned complaints={pruned['complaints_pruned']}, foia={pruned['foia_pruned']}, audit={pruned['audit_pruned']}",
                conn=conn,
            )
    if keys_to_remove:
        remove_storage_objects(keys_to_remove)
    return {"ran": True, **pruned}


@router.post("/run-offsite", response_model=OffsiteRunOut, response_model_exclude_unset=True)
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
        raise HTTPException(
            status_code=502,
            detail=f"Offsite backup failed{_refusal(exc)}; check bucket name, credentials, and API logs.",
        ) from exc
    record_event(user["username"], "backup.run_offsite", "backup", str(res.get("object_key") or ""), f"Uploaded {res.get('object_key')}")
    return res


@router.post("/run-retention", response_model=RetentionRunOut, response_model_exclude_unset=True)
def trigger_retention_policies(
    user: dict = Depends(require_infra_admin),
    _reauth: dict = Depends(require_recent_reauth),
):
    require_not_demo_mode("Running retention pruning")
    # audit-exempt: run_retention_policies records what was deleted
    return run_retention_policies(actor_username=user["username"], force=True, ask=True)
