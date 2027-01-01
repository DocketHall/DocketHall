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

"""The SQL behind the offsite backup policy, the launch checks and the list of stored files."""
from __future__ import annotations

from psycopg import sql

from ..db.rows import Conn, Row, returned_row
from ..registry.module_parts import SavedCopies, StoredFiles


def offsite_policy(conn: Conn) -> Row | None:
    """The saved policy. Its key is still encrypted."""
    return conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
    ).fetchone()


def offsite_config(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'offsite_backup_policy'"
    ).fetchone()


def first_admin(conn: Conn) -> Row | None:
    return conn.execute("SELECT is_default_password FROM users WHERE username = 'admin'").fetchone()


def count_rows(conn: Conn, table: str) -> int:
    return int(returned_row(conn.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table))))[0] or 0)


def files_named_in(conn: Conn, files: StoredFiles) -> list[Row]:
    """The key of each file named in a column of a table, and the label of its row."""
    return conn.execute(
        f"SELECT {files.column} AS key, {files.label_sql} AS label FROM {files.table} WHERE {files.column} <> ''"
    ).fetchall()


def ids_with_copies(conn: Conn, copies: SavedCopies) -> set[int]:
    """The rows that a kind of file is made from."""
    return {int(row[0]) for row in conn.execute(f"SELECT id FROM {copies.table}").fetchall()}
