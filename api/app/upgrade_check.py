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

"""Look for stored records that would stop an upgrade, before it is deployed.

``scripts/check-stored-data.sh`` runs it from the new version's image against the running site's database::

    python -m app.upgrade_check

It only reads: the connection refuses writes. It ends with 0 when nothing is in the way, and with 3 after
listing the records to correct.
"""

import sys

from psycopg import sql

from . import migrations, registry, tenancy
from .db import conninfo
from .modules import register_builtin_modules
from .rows import Conn, named_rows

PROBLEMS_FOUND = 3
_LISTED = 50


def find_problems() -> dict[str, list[str]]:
    """The records that would stop the upgrade, by city. Cities with none are left out."""
    found: dict[str, list[str]] = {}
    # Not the pool, which prepares the database login as it opens.
    connection: Conn = Conn.connect(conninfo(), row_factory=named_rows)
    with connection as conn:
        conn.read_only = True
        conn.execute("SET LOCAL statement_timeout = 0")  # a large city's tables may take a while to read
        cities = tenancy.active_tenants(conn) if tenancy.is_multi_tenant() else [("default", "public")]
        for slug, schema in cities:
            conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
            if problems := migrations.stored_problems(conn, registry.module_migrations()):
                found[slug] = problems
    return found


def main() -> int:
    register_builtin_modules()
    found = find_problems()
    if not found:
        print("No stored record is in the way of this version.")
        return 0
    for slug, problems in found.items():
        print(f"City {slug}: {len(problems)} record(s) to correct first", file=sys.stderr)
        for problem in problems[:_LISTED]:
            print(f"  {problem}", file=sys.stderr)
        if len(problems) > _LISTED:
            print(f"  ... and {len(problems) - _LISTED} more", file=sys.stderr)
    return PROBLEMS_FOUND


if __name__ == "__main__":
    sys.exit(main())
