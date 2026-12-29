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

"""Is a stored file still used? One file may be named by several records, such as a permit's document and the survey
on its parcel, so a file is deleted only when nothing names it any more."""

import logging

import psycopg
from psycopg import sql

from .db import pool
from .module_parts import StoredFiles
from .registry import get_all_registered_modules
from .rows import Conn
from .storage import remove_storage_objects
from .tenancy import strip_tenant_prefix, tenant_object_key

logger = logging.getLogger(__name__)

# What every city has. Each module lists its own columns in ``Files.stored``. A web version that names the file it was
# made from is left out on purpose: it goes on naming that file after the file is gone.
SHARED_COLUMNS: tuple[StoredFiles, ...] = (
    StoredFiles("site_settings", "city_logo_key", "Site branding: {label}", "'city logo'"),
    StoredFiles("site_settings", "hero_image_key", "Site branding: {label}", "'hero image'"),
    StoredFiles("address_verifications", "proof_file_key", "Proof of address, request {label}"),
    StoredFiles(
        "pdf_original_versions", "object_key", "Original file kept before an accessibility update: {label}",
        "source_type || ':' || source_id::text",
    ),
)


def file_columns() -> tuple[StoredFiles, ...]:
    """Every column that names a stored file."""
    return (*SHARED_COLUMNS, *(files for module in get_all_registered_modules() for files in module.files.stored))


def _names_in_text(conn: Conn, keys: list[str]) -> set[str]:
    """The files named in text, such as a picture in the City Code. The text is read only for a file of its folders."""
    named: set[str] = set()
    for embedded in (module.files.embedded for module in get_all_registered_modules()):
        if embedded and any(key.startswith(embedded.folders) for key in keys):
            named |= {strip_tenant_prefix(key) for key, _ in embedded.find(conn)}
    return named


def unused_files(conn: Conn, keys: list[str]) -> list[str]:
    """Those of these files that no record names. Ask after the rows are changed or deleted."""
    # Some rows name a file with the city's folder and some without it.
    plain = {key: strip_tenant_prefix(key) for key in keys if key}
    # Include parent PDF keys so `.source.json` sidecars stay as long as their PDF is referenced.
    lookup = set(plain.values()) | {name.removesuffix(".source.json") for name in plain.values() if name.endswith(".source.json")}
    either = [form for name in lookup for form in (name, tenant_object_key(name))]
    named = [
        sql.SQL("SELECT {0} FROM {1} WHERE {0} = ANY(%s)").format(sql.Identifier(files.column), sql.Identifier(files.table))
        for files in file_columns()
    ]
    rows = conn.execute(sql.SQL(" UNION ").join(named), [either] * len(named)).fetchall()
    used = {strip_tenant_prefix(row[0]) for row in rows} | _names_in_text(conn, list(plain.values()))
    return [
        key for key, name in plain.items()
        if name not in used and not (name.endswith(".source.json") and name.removesuffix(".source.json") in used)
    ]


def remove_unused_files(keys: list[str]) -> None:
    """Delete those of these files that no record names. Call it once the change to the records is saved."""
    # harmless: without it, the answer is the same after a question to the database
    if not any(keys):
        return
    try:
        with pool.connection() as conn:
            unused = unused_files(conn, keys)
    except psycopg.Error:  # The change is saved and must not look failed. The storage screen lists what is left over.
        logger.exception("Could not find out whether stored files are still used; they are kept")
        return
    remove_storage_objects(unused)
