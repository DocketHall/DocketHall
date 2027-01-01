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

"""Look for stored data that would stop an upgrade, before it is deployed.

``scripts/check-stored-data.sh`` runs it from the new version's image against the running site's database::

    python -m app.upgrade_check

It only reads: the connection refuses writes. It ends with 0 when nothing is in the way, and with 3 after
listing the records to correct, or when the database is too old for this version.
"""

from collections.abc import Iterator
import sys

from psycopg import sql

from . import migrations, registry, tenancy
from .db import read_only_connection
from .modules import register_builtin_modules
from .db.rows import Conn, returned_row
from .text.words import counted

PROBLEMS_FOUND = 3
_LISTED = 50


def _each_city(conn: Conn) -> Iterator[str]:
    """The name of each city, with the connection reading its tables."""
    cities = [("default", "public")]
    found = "SELECT to_regclass('public.platform_tenants') IS NOT NULL AS found"
    if tenancy.is_multi_tenant() and returned_row(conn.execute(found))["found"]:
        cities = tenancy.active_tenants(conn)
    for slug, schema in cities:
        conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
        yield slug


def refuse_earlier_version() -> None:
    """Stop, having changed no stored data, if a city's database is too old for this version."""
    with read_only_connection() as conn:
        for slug in _each_city(conn):
            if refused := migrations.refusal(conn, registry.folded_migrations()):
                raise RuntimeError(f"City {slug}: {refused}")


def find_problems() -> dict[str, list[str]]:
    """What would stop the upgrade, by city. Cities with nothing in the way are left out."""
    with read_only_connection() as conn:
        found = {
            slug: migrations.stored_problems(conn, registry.module_migrations(), registry.folded_migrations())
            for slug in _each_city(conn)
        }
    return {slug: problems for slug, problems in found.items() if problems}


def main() -> int:
    register_builtin_modules()
    found = find_problems()
    if not found:
        print("No stored data is in the way of this version.")
        return 0
    for slug, problems in found.items():
        print(f"City {slug}: {counted(len(problems), 'thing')} in the way", file=sys.stderr)
        for problem in problems[:_LISTED]:
            print(f"  {problem}", file=sys.stderr)
        if len(problems) > _LISTED:
            print(f"  ... and {len(problems) - _LISTED} more", file=sys.stderr)
    return PROBLEMS_FOUND


if __name__ == "__main__":
    sys.exit(main())
