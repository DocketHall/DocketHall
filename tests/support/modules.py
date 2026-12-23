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

"""Install the made-up module in tests/fixtures/modules while a test runs."""

from __future__ import annotations

from contextlib import contextmanager
import sys

from tests.support.paths import REPO

FOLDER = REPO / "tests" / "fixtures" / "modules"
GARDEN_PLOTS = "app.modules.garden_plots"


@contextmanager
def garden_plots_installed(app, monkeypatch):
    """The app as it is after the module's folder is added and the server restarted."""
    from app import main, modules, rate_limit, registry, startup

    monkeypatch.setattr(modules, "__path__", [*modules.__path__, str(FOLDER)])
    monkeypatch.setattr(registry, "_REGISTERED", dict(registry._REGISTERED))
    monkeypatch.setattr(rate_limit, "_RULES", list(rate_limit._RULES))
    routes = list(app.router.routes)
    [module] = modules.find_modules([str(FOLDER)])
    try:
        registry.register_module(module)
        main.include_module(module)
        startup.bootstrap_tenant_schema("default", "public")
        yield module
    finally:
        app.router.routes[:] = routes
        for name in [n for n in sys.modules if n.startswith(GARDEN_PLOTS)]:
            del sys.modules[name]
