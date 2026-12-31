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

"""Add the made-up module in tests/fixtures/modules, or leave a real one out, while a test runs."""

from __future__ import annotations

from contextlib import contextmanager
import sys

from tests.support.paths import REPO
from tests.support.payments import turn_off

FOLDER = REPO / "tests" / "fixtures" / "modules"
GARDEN_PLOTS = "app.modules.garden_plots"


@contextmanager
def garden_plots_installed(app, monkeypatch):
    """The app as it is after the module's folder is added and the server restarted."""
    from app import main, modules, registry, tenancy
    from app.limits import rate_limit
    from app.registry import module_checks
    from app.setup import startup
    from app.db import pool

    monkeypatch.setattr(modules, "__path__", [*modules.__path__, str(FOLDER)])
    monkeypatch.setattr(registry, "_REGISTERED", dict(registry._REGISTERED))
    monkeypatch.setattr(rate_limit, "_RULES", list(rate_limit._RULES))
    routes = list(app.router.routes)
    [module] = modules.find_modules([str(FOLDER)])
    module_checks.check([*registry.get_all_registered_modules(), module])
    try:
        registry.register_module(module)
        main.include_module(module)
        startup.bootstrap_tenant_schema("default", "public")
        yield module
    finally:
        for slug, schema in tenancy.all_cities():
            with tenancy.tenant_context(slug, schema), pool.connection() as conn:
                conn.execute("DROP TABLE IF EXISTS garden_plots")
                conn.execute("DELETE FROM core_sla_rules WHERE module_id = 'garden_plots'")
                conn.execute("DELETE FROM schema_migrations WHERE version LIKE 'garden_plots:%'")
        app.router.routes[:] = routes
        for name in [n for n in sys.modules if n.startswith(GARDEN_PLOTS)]:
            del sys.modules[name]


def switch_off(_monkeypatch, module_id):
    """The city turned the module off. Takes what ``leave_out`` takes, for tests of both."""
    turn_off(module_id)


def leave_out(monkeypatch, module_id):
    """The app as it is with one module's folder deleted, as far as the other modules can tell."""
    from app import registry

    left = {name: module for name, module in registry._REGISTERED.items() if name != module_id}
    assert left != registry._REGISTERED, f"There is no module {module_id}"
    monkeypatch.setattr(registry, "_REGISTERED", left)
