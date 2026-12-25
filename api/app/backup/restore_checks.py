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

"""Reads an archive and checks all of it, before a restore changes anything."""
import hashlib
import json
import zipfile

from fastapi import HTTPException

from .. import migrations
from ..migrations import TABLES_VERSION
from ..registry import folded_migrations, get_all_registered_modules
from ..tenancy import strip_tenant_prefix, tenant_object_key
from . import zip_reading
from .tables import _ACCOUNT_TABLES, _CORE_TABLES, _OPTIONAL_CORE_TABLES, BACKUP_FORMAT


_EARLIER_BACKUP_FORMATS = {"dockethall-backup-v1", "civicdesk-backup-v1"}


def read_manifest(zf: zipfile.ZipFile) -> tuple[dict, set[str], int]:
    """Returns the manifest, the member names and the bytes unpacked so far."""
    total_uncompressed = sum(info.file_size for info in zf.infolist())
    if total_uncompressed > zip_reading.MAX_IMPORT_DECOMPRESSED_BYTES:
        raise HTTPException(status_code=413, detail="Backup archive exceeds maximum uncompressed size")
    names = set(zf.namelist())
    if "manifest.json" not in names:
        raise HTTPException(status_code=400, detail="Archive is missing manifest.json")
    manifest_bytes = zip_reading.read_zip_member_bounded(zf, "manifest.json", zip_reading.MAX_IMPORT_MANIFEST_BYTES)
    actual_decompressed = len(manifest_bytes)
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if isinstance(manifest, dict) and manifest.get("format") in _EARLIER_BACKUP_FORMATS:
        raise HTTPException(
            status_code=400,
            detail="This archive was made by an earlier version of DocketHall that this version cannot restore. Nothing was changed.",
        )
    if not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT:
        raise HTTPException(status_code=400, detail="Unsupported backup archive format")
    return manifest, names, actual_decompressed


def verify_stored_files(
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
        remaining_budget = max(0, zip_reading.MAX_IMPORT_DECOMPRESSED_BYTES - actual_decompressed)
        actual_sha, member_bytes = zip_reading.sha256_zip_member(zf, arc_path, max_bytes=remaining_budget)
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


def _read_table(zf: zipfile.ZipFile, path: str, expected_sha: str, max_bytes: int) -> tuple[list[dict], int]:
    """The rows of one table, checked against the manifest, and the bytes unpacked."""
    tbl_bytes = zip_reading.read_zip_member_bounded(zf, path, max_bytes)
    if hashlib.sha256(tbl_bytes).hexdigest() != expected_sha:
        raise HTTPException(status_code=400, detail=f"Checksum mismatch for {path}")
    rows = json.loads(tbl_bytes.decode("utf-8"))
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise HTTPException(status_code=400, detail=f"Invalid table payload structure in {path}")
    return rows, len(tbl_bytes)


class ArchivedTables:
    """The tables to restore, all of them checked. Each is read again when it is needed: together they may not fit in memory."""

    def __init__(self, zf: zipfile.ZipFile) -> None:
        self._zf = zf
        self._checksums: dict[str, str] = {}
        self._broken_links: dict[str, list[tuple[str, set]]] = {}
        self.row_counts: dict[str, int] = {}

    def check(self, tname: str, expected_sha: str, max_bytes: int) -> int:
        """Read the table once, to refuse a bad one before anything changes. Returns the bytes unpacked."""
        rows, unpacked = _read_table(self._zf, f"data/{tname}.json", expected_sha, max_bytes)
        self._checksums[tname] = expected_sha
        self.row_counts[tname] = len(rows)
        return unpacked

    def rows(self, tname: str) -> list[dict]:
        """The rows of a table, or none when the archive does not have it."""
        if not self.row_counts.get(tname):
            return []
        rows, _ = _read_table(self._zf, f"data/{tname}.json", self._checksums[tname], zip_reading.MAX_IMPORT_TABLE_JSON_BYTES)
        for column, present in self._broken_links.get(tname, []):
            for row in rows:
                if row.get(column) not in present:
                    row[column] = None
        return rows

    def clear_broken_links(self) -> None:
        """Empty references to rows of a module that was not in the app when the archive was made, but is now."""
        modules = get_all_registered_modules()
        tables = {table for module in modules for table, _, _, _ in module.backup_tables}
        for link in (link for module in modules for link in module.table_links if link.parent in tables):
            present = {row.get("id") for row in self.rows(link.parent)}
            self._broken_links.setdefault(link.table, []).append((link.column, present))


def check_archived_tables(
    zf: zipfile.ZipFile, manifest: dict, names: set[str], export_tables: list, has_users: bool, actual_decompressed: int
) -> ArchivedTables:
    """Check the file of each table to restore against the manifest."""
    raw_table_checksums = manifest.get("table_checksums")
    if not isinstance(raw_table_checksums, dict) or not raw_table_checksums:
        raise HTTPException(status_code=400, detail="Archive manifest is missing table_checksums")
    tables = ArchivedTables(zf)
    core_names = {t for t, _, _, _ in _CORE_TABLES}
    for tname, _, _, _ in export_tables:
        if tname in _ACCOUNT_TABLES and not has_users:
            continue
        path = f"data/{tname}.json"
        if path not in names:
            if tname in core_names and tname not in _OPTIONAL_CORE_TABLES:
                raise HTTPException(status_code=400, detail=f"Archive missing {path}")
            continue
        expected_tbl_sha = raw_table_checksums.get(path)
        if not isinstance(expected_tbl_sha, str) or not expected_tbl_sha:
            raise HTTPException(status_code=400, detail=f"Archive manifest missing checksum for {path}")
        remaining_budget = max(0, zip_reading.MAX_IMPORT_DECOMPRESSED_BYTES - actual_decompressed)
        actual_decompressed += tables.check(
            tname, expected_tbl_sha, min(zip_reading.MAX_IMPORT_TABLE_JSON_BYTES, remaining_budget)
        )
    return tables


def versions_made_with(tables: ArchivedTables) -> set[str]:
    """The migrations that the city had when the archive was made."""
    return {str(row.get("version")) for row in tables.rows("schema_migrations")}


def refuse_too_old(tables: ArchivedTables) -> None:
    """What a folded migration did cannot be done again on the archived rows."""
    release = migrations.release_to_install_first(
        versions_made_with(tables) | {TABLES_VERSION}, folded_migrations()
    )
    if release:
        raise HTTPException(
            status_code=400,
            detail=migrations.TOO_OLD.format(what="archive", first="Restore it into", release=release),
        )


def require_active_admin(users: list[dict]) -> None:
    """Restoring the users table must not leave the site without anyone who can manage it."""
    if not any(
        (r.get("role") or "").strip().lower() == "admin" and bool(r.get("is_active"))
        for r in users
    ):
        raise HTTPException(
            status_code=400,
            detail="Archive users.json must contain at least one active admin user",
        )
