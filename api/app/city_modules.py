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

"""Give a city a module that was made for it, or take it away again.

Run it in the API's container::

    python -m app.city_modules list
    python -m app.city_modules give garden_plots --city oakridge
    python -m app.city_modules take garden_plots --city oakridge

``--city`` is the city's short name, needed only where one stack serves several cities. The change takes
effect at once. Taking a module away keeps its records, which are there again if it is given back.
"""

import argparse
from collections.abc import Sequence
import sys

from .text.stand_ins import SERVER
from . import registry, tenancy
from .audit import record_audit
from .db import open_pool, pool
from .modules import register_builtin_modules


def _city_only_ids() -> list[str]:
    return [m.id for m in registry.get_all_registered_modules() if m.city_only]


def list_modules() -> list[str]:
    """One line for each city-only module, naming the cities that have it."""
    having: dict[str, list[str]] = {module_id: [] for module_id in _city_only_ids()}
    for slug, schema in tenancy.all_cities():
        with tenancy.tenant_context(slug, schema), pool.connection() as conn:
            for module in registry.modules_of_city(conn):
                if module.city_only:
                    having[module.id].append(slug)
    return [f"{module_id}: {', '.join(cities) or 'no city'}" for module_id, cities in having.items()]


def change(action: str, module_id: str, city: str) -> str:
    """Give or take a module, and say what happened. ValueError when there is no such module or city."""
    if module_id not in _city_only_ids():
        raise ValueError(f"{module_id!r} is not a city-only module. There are: {', '.join(_city_only_ids()) or 'none'}")
    found = dict(tenancy.all_cities()).get(city)
    if found is None:
        raise ValueError(f"There is no active city {city!r}")
    with tenancy.tenant_context(city, found), pool.connection() as conn:
        give = action == "give"
        changed = registry.give_module(conn, module_id) if give else registry.take_module(conn, module_id)
        if not changed:
            return f"No change: {city} {'already has' if give else 'does not have'} {module_id}"
        done = "Given to" if give else "Taken from"
        record_audit(SERVER, f"module.{'given' if give else 'taken'}", "modules", module_id, f"{done} the city", conn=conn)
    return f"{done} {city}: {module_id}"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.city_modules", description="Modules made for particular cities.")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="show the city-only modules and who has them")
    for action, text in (("give", "give a city a module, switched on"), ("take", "take a module away, keeping its records")):
        command = actions.add_parser(action, help=text)
        command.add_argument("module")
        command.add_argument("--city", default="default", help="the city's short name (default: the only city)")
    args = parser.parse_args(argv)
    register_builtin_modules()
    open_pool()
    try:
        print("\n".join(list_modules()) if args.action == "list" else change(args.action, args.module, args.city))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        pool.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
