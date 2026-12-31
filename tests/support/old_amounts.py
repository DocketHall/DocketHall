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

"""The tables as they were before amounts became whole cents, for tests of the upgrade."""
from contextlib import contextmanager

from app.db import pool


@contextmanager
def before(change, kind="TEXT NOT NULL DEFAULT ''"):
    """A connection that sees the old columns of a ``TextToCents`` change in place of the new. Nothing is kept."""
    with pool.connection() as conn:
        for old in change.amounts:
            for name, _ in old.into:
                conn.execute(f"ALTER TABLE {old.table} DROP COLUMN {name}")
            conn.execute(f"ALTER TABLE {old.table} ADD COLUMN {old.column} {kind}")
        yield conn
        conn.rollback()


def removed(conn, table):
    """What the Audit Log says was removed from this table because it was not an amount."""
    return [row[0] for row in conn.execute(
        "SELECT summary FROM core_audit_log WHERE action = 'system.removed_unreadable_amount' AND target_type = %s ORDER BY id", (table,)
    ).fetchall()]
