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

"""Puts a checked archive back: the tables in one transaction, then the stored files."""
import logging
import mimetypes
import os
import secrets
import zipfile
from collections.abc import Callable
from datetime import datetime

from fastapi import HTTPException
from psycopg import IntegrityError, sql
from psycopg.types.json import Jsonb

from .. import external_search, migrations
from ..auth.sessions import is_full_admin
from ..db import pool
from ..migrations import TABLES_VERSION, version_of
from ..registry import get_all_registered_modules, module_migrations
from ..rows import Conn, Row
from ..site_settings.queries import keep_latest_backup_time
from ..storage import document_bucket, document_storage
from ..tenancy import strip_tenant_prefix, tenant_object_key
from ..webhooks import validate_target_url
from . import encrypted, restore_checks
from .kept_secrets import KeptSecrets
from .s3_endpoint import resolve_s3_endpoint_target
from .tables import _ACCOUNT_TABLES, get_export_tables


logger = logging.getLogger(__name__)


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


def _is_refused(check, url: str) -> bool:
    try:
        check(url)
    except Exception:
        logger.debug("Address refused", exc_info=True)
        return True
    return False


def _has_unsafe_webhook_url(row: dict) -> bool:
    url = str(row.get("target_url") or "").strip()
    return bool(url) and _is_refused(validate_target_url, url)


def _has_unsafe_integration_url(row: dict) -> bool:
    cfg = row.get("config")
    if not isinstance(cfg, dict):
        return False
    s3_ep = str(cfg.get("s3_endpoint") or "").strip()
    if s3_ep and _is_refused(resolve_s3_endpoint_target, s3_ep):
        return True
    urls = [cfg.get(key) for key in ("api_url", "webhook_url", "endpoint", "url")]
    ext_urls = cfg.get("external_search_urls")
    if isinstance(ext_urls, list):
        urls.extend(ext_urls)
    cleaned = (str(u or "").strip() for u in urls)
    return any(u and _is_refused(external_search.validate_public_url, u) for u in cleaned)


def _has_unsafe_imported_url(tname: str, row: dict) -> bool:
    """Return True if an imported webhook or integration row contains an unvalidated or private/loopback URL."""
    if tname == "outbound_webhooks":
        return _has_unsafe_webhook_url(row)
    if tname == "core_integrations":
        return _has_unsafe_integration_url(row)
    return False


# Integer references to users.id whose names do not end in "user_id".
_USER_ID_COLUMNS = frozenset({"created_by", "uploaded_by", "submitted_by", "reviewed_by"})


def _map_archived_user_ids(manifest: dict, current_users: list[Row]) -> dict[int, int]:
    """Map user ids in an archive without users to the same people's ids on this site.

    Ids are reassigned when a site is rebuilt, so accounts are matched by username.
    """
    names = manifest.get("user_names")
    if not isinstance(names, dict):
        raise HTTPException(status_code=400, detail="Archive manifest is missing user_names")
    by_name = {str(u["username"]).strip().lower(): u["id"] for u in current_users}
    mapped: dict[int, int] = {}
    for old_id, name in names.items():
        new_id = by_name.get(str(name).strip().lower())
        if new_id is not None and str(old_id).isdigit():
            mapped[int(old_id)] = new_id
    return mapped


_OBJECT_KEY_VALUE_COLUMNS = frozenset({
    "object_key", "coi_object_key", "city_logo_key", "hero_image_key", "fulfillment_object_key",
    "attachment_key", "uploaded_packet_key", "uploaded_minutes_key", "image_key", "source_object_key", "proof_file_key", "photo_object_key",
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


# ``_must_stay_off`` and ``_restored_value`` decide these.
_ALWAYS_WRITTEN = {"enabled", "token"}


def _restored_value(tname: str, c: str, v, jsonb_cols):
    """Make a new token for a subscriber, as archives leave it out, and wrap JSON columns."""
    if tname == "public_subscriptions" and c == "token" and not v:
        v = secrets.token_urlsafe(24)
    if c in jsonb_cols and v is not None:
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
    manifest: dict, tables: restore_checks.ArchivedTables, export_tables: list, has_users: bool
) -> list[str]:
    """Replace the tables in one transaction, committed before any file is uploaded.

    Returns the passwords, keys and two-factor settings that have to be entered again.
    """
    with pool.connection() as conn:
        kept = KeptSecrets(conn, manifest)
        backed_up = conn.execute("SELECT last_backup_at FROM site_settings WHERE id = 1").fetchone()
        user_id_map: dict[int, int] = {}
        if not has_users:
            user_id_map = _map_archived_user_ids(
                manifest, conn.execute("SELECT id, username, created_at FROM users").fetchall()
            )
        else:
            conn.execute("TRUNCATE TABLE sessions, personal_access_tokens, password_reset_tokens, oidc_states CASCADE")

        # Which migrations have run describes these tables, not the archived rows, so it stays.
        export_tables = [entry for entry in export_tables if entry[0] != "schema_migrations"]
        truncate_targets = [t for t, _, _, _ in reversed(export_tables) if (t not in _ACCOUNT_TABLES or has_users)]
        conn.execute(
            sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(
                sql.SQL(", ").join(sql.Identifier(t) for t in truncate_targets)
            )
        )
        made_with = restore_checks.versions_made_with(tables)
        repeated = [m for m in (*migrations.MIGRATIONS, *module_migrations()) if m.repeat_on_restore and m.version not in made_with]
        for migration in repeated:
            migration.make_way(conn)
        # Some references name a table that is filled later, so they are checked at commit.
        conn.execute("SET CONSTRAINTS ALL DEFERRED")
        for tname, cols, jsonb_cols, has_serial in export_tables:
            rows = tables.rows(tname)
            if not rows:
                continue
            kept.fill(tname, rows)
            # A column added since the archive was made takes its default, except where a check must fill it.
            cols = [*cols, *(column for migration in repeated for table, column in migration.old_columns if table == tname)]
            cols = [c for c in cols if c in _ALWAYS_WRITTEN or any(c in row for row in rows)]
            _restore_table(conn, tname, cols, jsonb_cols, has_serial, rows, has_users, user_id_map)
            del rows  # before the next table is read
        for migration in repeated:
            migration.apply(conn)
        for module in get_all_registered_modules():
            # Its tables are empty now, as in a new city.
            if module.add_defaults and version_of(module.id, TABLES_VERSION) not in made_with:
                module.add_defaults(conn)
        _keep_backup_date(conn, manifest, backed_up["last_backup_at"] if backed_up else None)
        return kept.finish()


def _keep_backup_date(conn: Conn, manifest: dict, before: datetime | None) -> None:
    """The archive just restored is a backup, and was made before its own date was noted."""
    try:
        made = datetime.fromisoformat(str(manifest.get("exported_at")))
    except ValueError:
        made = None
    keep_latest_backup_time(conn, before, made)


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


def restore_archive(tmp_path: str, user: dict, ask: Callable[[], None]) -> dict:
    """Validate backup ZIP, `ask`, then restore database tables and upload restored files to object storage."""
    if not zipfile.is_zipfile(tmp_path):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid .zip archive")

    with zipfile.ZipFile(tmp_path, "r") as zf:
        manifest, names, unpacked = restore_checks.read_manifest(zf)
        # Verify binary checksums before modifying state (streaming to avoid memory spikes)
        file_keys_to_restore, unpacked = restore_checks.verify_stored_files(zf, manifest, names, unpacked)
        has_users = ("data/users.json" in names) and is_full_admin(user)
        export_tables = get_export_tables()
        tables = restore_checks.check_archived_tables(zf, manifest, names, export_tables, has_users, unpacked)
        restore_checks.refuse_too_old(tables)
        if has_users:
            restore_checks.require_active_admin(tables.rows("users"))
        ask()
        # Commit Postgres restore before uploading files so table locks and pool connections
        # are not held across object-storage network I/O.
        tables.clear_broken_links()
        try:
            must_reenter = _restore_database(manifest, tables, export_tables, has_users)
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
        "row_counts": tables.row_counts,
        "restored_files": restored_files,
        "must_reenter": must_reenter,
        # What the archive says it was made without.
        "warnings": [str(w) for w in manifest.get("warnings") or []],
    }


def open_encrypted(path: str, password: str) -> str:
    """The path of the archive, decrypted first if it needs to be."""
    if not encrypted.is_encrypted(path):
        return path
    if not password:
        with pool.connection() as conn:
            password = encrypted.saved_password(conn)
    if not password:
        raise HTTPException(status_code=400, detail="This archive is encrypted. Enter its archive password.")
    try:
        readable = encrypted.decrypt_file(path, password)
    except encrypted.CannotDecrypt as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    os.unlink(path)
    return readable
