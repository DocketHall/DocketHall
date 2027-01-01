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

"""Writes an archive: the tables, the copies for people to read and the stored files."""
from contextlib import suppress
import hashlib
import json
import logging
import os
import tempfile
import zipfile
from datetime import date, datetime, UTC
from decimal import Decimal

from psycopg import sql

from ..db import pool
from ..integrations.queries import merge_provider_config
from ..registry.module_parts import ReadableCopy
from ..registry import get_all_registered_modules
from ..db.rows import Conn
from ..storage import BACKUP_ARCHIVE, document_bucket, document_storage
from ..tenancy import get_current_tenant_slug, tenant_object_key
from .. import storage
from . import zip_reading
from .kept_secrets import SECRET_KEY_RE, note_left_out
from .spool import SPOOL_PREFIX, spool_dir
from .tables import _ACCOUNT_TABLES, BACKUP_FORMAT, get_export_tables
from ..text.words import counted


logger = logging.getLogger(__name__)



def _strip_secret_config_keys(obj):
    """Recursively blank out secret-like keys inside integration JSONB configs before export."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if SECRET_KEY_RE.search(str(k)):
                out[k] = "" if isinstance(v, str) or v is None else _strip_secret_config_keys(v)
            else:
                out[k] = _strip_secret_config_keys(v)
        return out
    if isinstance(obj, list):
        return [_strip_secret_config_keys(x) for x in obj]
    return obj


def _json_val(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def _default_fetch_table(conn: Conn, table: str, cols: list[str]) -> list[dict]:
    col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    order_sql = sql.SQL(" ORDER BY id ASC") if "id" in cols else sql.SQL("")
    query = sql.SQL("SELECT {} FROM {}{}").format(col_sql, sql.Identifier(table), order_sql)
    rows = conn.execute(query).fetchall()
    return [{c: _json_val(row[c]) for c in cols} for row in rows]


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
                yield {c: _json_val(row[c]) for c in cols}


# Columns that hold the key of a stored file, in tables no module owns.
_OBJECT_KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "site_settings": ("city_logo_key", "hero_image_key"),
    "address_verifications": ("proof_file_key",),
    "accessible_html_companions": ("source_object_key",),
    "pdf_original_versions": ("object_key",),
}


def _readable_copies() -> list[ReadableCopy]:
    return [m.readable_copy for m in get_all_registered_modules() if m.readable_copy]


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
    zf: zipfile.ZipFile, conn: Conn, tname: str, cols: list[str], object_keys: list[str], keep_rows: bool,
    left_out: dict,
) -> tuple[int, str, list[dict]]:
    """Stream one table into the archive. Returns (count, SHA-256, the rows kept for the readable copies).

    Stored-file keys and code section ids found on the way are added to the two lists.
    """
    arc_table = f"data/{tname}.json"
    hasher = hashlib.sha256()
    rows: list[dict] = []
    count = 0
    key_cols = _OBJECT_KEY_COLUMNS.get(tname, ()) or tuple(
        files.column for module in get_all_registered_modules() for files in module.files.stored if files.table == tname
    )

    with zf.open(arc_table, "w") as out_f:
        out_f.write(b"[")
        hasher.update(b"[")
        first = True
        for raw_row in _iter_table_rows(conn, tname, cols):
            note_left_out(left_out, tname, raw_row)
            row = _sanitize_export_row(tname, raw_row)
            encoded = json.dumps(row, indent=2).encode("utf-8")
            chunk = (b"\n" if first else b",\n") + encoded
            out_f.write(chunk)
            hasher.update(chunk)
            first = False
            count += 1

            if keep_rows:
                rows.append(row)
            for kc in key_cols:
                val = row.get(kc)
                if val:
                    object_keys.append(val)

        tail = b"\n]" if not first else b"]"
        out_f.write(tail)
        hasher.update(tail)
    return count, hasher.hexdigest(), rows


def _write_tables(zf: zipfile.ZipFile, include_users: bool) -> dict:
    """Write every table as JSON, and gather what the rest of the export needs from them."""
    readable = {"site_settings", *(t for copy in _readable_copies() for t in copy.tables)}
    out: dict = {
        "row_counts": {},
        "table_checksums": {},
        "readable": {t: [] for t in readable},
        "object_keys": [],
        "secrets_left_out": {"integrations": {}, "two_factor": []},
    }
    with pool.connection() as conn, conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        user_names = {
            str(r["id"]): r["username"] for r in conn.execute("SELECT id, username FROM users").fetchall()
        }
        for tname, cols, _, _ in get_export_tables():
            if tname in _ACCOUNT_TABLES and not include_users:
                continue
            count, checksum, rows = _write_table_json(
                zf, conn, tname, cols, out["object_keys"], tname in readable, out["secrets_left_out"]
            )
            if rows:
                out["readable"][tname] = rows
            out["row_counts"][tname] = count
            out["table_checksums"][f"data/{tname}.json"] = checksum
    out["user_names"] = user_names
    return out


_NOT_LISTED = "Could not list the stored files in "


def _add_embedded_file_keys(storage_client, bucket: str, object_keys: list[str]) -> list[str]:
    """Files that are named in text, such as pictures in the city code, are found by their folder.

    Returns a warning for each folder that could not be listed, as its files are then left out.
    """
    warnings: list[str] = []
    for folder in (f for m in get_all_registered_modules() if m.files.embedded for f in m.files.embedded.folders):
        try:
            for obj in storage_client.list_objects(bucket, prefix=tenant_object_key(folder), recursive=True):
                if key := getattr(obj, "object_name", ""):
                    object_keys.append(key)
        except Exception as exc:
            logger.warning("The files in %s could not be listed for the backup", folder, exc_info=True)
            warnings.append(f"{_NOT_LISTED}{folder}: {exc}")
    return warnings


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


def _copy_template_sidecar(
    zf: zipfile.ZipFile, storage_client, bucket: str, key: str, seen_keys: set[str], file_checksums: dict[str, str],
) -> None:
    """Copy a generated legislative PDF's `.source.json` sidecar if present."""
    if not ((key.startswith("agendas/") or "/agendas/" in key) and key.lower().endswith(".pdf")):
        return
    sidecar_key = f"{key}.source.json"
    if sidecar_key in seen_keys:
        return
    seen_keys.add(sidecar_key)
    try:
        sc_obj = storage_client.get_object(bucket, sidecar_key)
        try:
            sc_raw = storage.read_object_limited(sc_obj, 5 * 1024 * 1024)
        finally:
            sc_obj.close()
            sc_obj.release_conn()
        sc_arc = f"files/{sidecar_key}"
        zf.writestr(sc_arc, sc_raw, compress_type=zipfile.ZIP_DEFLATED)
        file_checksums[sc_arc] = hashlib.sha256(sc_raw).hexdigest()
    except Exception:
        logger.debug("No template sidecar found for %s", key, exc_info=True)


def _write_stored_files(
    zf: zipfile.ZipFile, object_keys: list[str]
) -> tuple[dict[str, str], list[str]]:
    """Copy the stored files in. Returns their SHA-256 sums and what could not be included."""
    file_checksums: dict[str, str] = {}
    seen_keys: set[str] = set()
    current_slug = get_current_tenant_slug()
    storage_client = document_storage()
    bucket = document_bucket()
    warnings = _add_embedded_file_keys(storage_client, bucket, object_keys)
    for named in object_keys:
        key = named
        if not named.lstrip("/").startswith("tenants/"):
            with suppress(ValueError):  # Some rows name the file without the city's folder.
                key = tenant_object_key(named)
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
            _copy_template_sidecar(zf, storage_client, bucket, key, seen_keys, file_checksums)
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
        + "\nPasswords, keys and two-factor settings are left out. A restore keeps those the server already has\n"
        "where the settings match, and lists the others to enter again.\n"
        + "\nTo restore onto a fresh DocketHall instance:\n"
        "Sign in as admin -> Manage Users -> Backup & Restore -> upload this .zip.\n",
    )


def build_backup_zip(include_users: bool, exported_by: str) -> str:
    with tempfile.NamedTemporaryFile(delete=False, prefix=SPOOL_PREFIX, suffix=".zip", dir=spool_dir()) as tmp:
        tmp_path = tmp.name

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 1. Stream machine-reconstructible JSON tables (never export plaintext integration, webhook, or subscription secrets)
            tables = _write_tables(zf, include_users)
            # 2. Copies for people to read, and the settings
            for copy in _readable_copies():
                for name, content in copy.write({t: tables["readable"][t] for t in copy.tables}).items():
                    zf.writestr(f"human/{name}", content)
            zf.writestr("human/preferences.json", json.dumps(tables["readable"]["site_settings"], indent=2))
            # 3. Binary files from object storage (documents + logo)
            file_checksums, warnings = _write_stored_files(zf, tables["object_keys"])
            # 4. Manifest & README
            manifest = {
                "format": BACKUP_FORMAT,
                "exported_at": datetime.now(UTC).isoformat(),
                "exported_by": exported_by,
                "includes_users": include_users,
                # Lets a restore without users give each record back to the right account.
                "user_names": tables["user_names"],
                # Names only, so that a restore can say what has to be entered again.
                "secrets_left_out": tables["secrets_left_out"],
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
        manifest = json.loads(zip_reading.read_zip_member_bounded(zf, "manifest.json", zip_reading.MAX_IMPORT_TABLE_JSON_BYTES))
        size = os.path.getsize(zip_path)
        if size > BACKUP_ARCHIVE.max_bytes:
            problems.append(
                f"The archive is {size // mib} MB, over the {BACKUP_ARCHIVE.max_bytes // mib} MB limit for a restore."
            )
        if unpacked > zip_reading.MAX_IMPORT_DECOMPRESSED_BYTES:
            problems.append(
                f"The archive unpacks to {unpacked // mib} MB, over the "
                f"{zip_reading.MAX_IMPORT_DECOMPRESSED_BYTES // mib} MB limit for a restore."
            )
        for info in infos:
            if info.filename.startswith("data/") and info.file_size > zip_reading.MAX_IMPORT_TABLE_JSON_BYTES:
                problems.append(
                    f"{info.filename} is {info.file_size // mib} MB, over the "
                    f"{zip_reading.MAX_IMPORT_TABLE_JSON_BYTES // mib} MB limit for one table."
                )
    warnings = manifest.get("warnings") or []
    unlisted = sum(1 for w in warnings if str(w).startswith(_NOT_LISTED))
    if unlisted:
        problems.append(f"{counted(unlisted, 'folder')} of stored files could not be listed, so their files may be missing; manifest.json names them.")
    if skipped := len(warnings) - unlisted:
        problems.append(f"{counted(skipped, 'stored file')} could not be included; manifest.json lists them.")
    return problems


def record_backup_warning(conn: Conn, problems: list[str]) -> None:
    """Remember what was wrong with the latest backup (or clear it) for the Backup page."""
    text = " ".join(problems)[:1000]
    if text:
        logger.warning("Backup archive has problems: %s", text)
    merge_provider_config(conn, "offsite_backup_policy", {"last_backup_warning": text})
