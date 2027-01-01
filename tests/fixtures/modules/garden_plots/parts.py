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


"""What the made-up module adds to pages that belong to the whole app."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.auth.roles import has_permission
from app.registry.module_parts import AccountItem, OpenCase
from app.registry.offers import Offer

PLOT = "Rose Lane"
counted = []


@dataclass(frozen=True)
class PlotNames(Offer):
    """What this module offers to others. A real one is in app/registry/offers.py, so that they need not import the module."""

    names: Callable[[], list[str]]


PLOT_NAMES = PlotNames(names=lambda: [PLOT])


def search(_conn, like):
    if like.strip("%").lower() not in PLOT.lower():
        return []
    return [{
        "module_id": "garden_plots", "module_label": "Garden Plot", "title": PLOT, "subtitle": "",
        "tab": "garden_plots", "href": "/services/garden_plots",
    }]


def public_figures(_conn):
    return [{"label": "Garden Plots Kept", "value": 1, "tab": "garden_plots"}]


def plots_to_weed(_conn, last_day):
    return [OpenCase(1, "PLOT-1", PLOT, "Weeds", "open", last_day(datetime.now(UTC) - timedelta(days=30)))]


def account_items(page):
    return [AccountItem(PLOT, f"Kept by {page.user['username']}", "active", "/services/garden_plots")]


def action_items(bell):
    if not has_permission(bell.user, "garden_plots.manage"):
        return []
    return [{
        "key": "garden_plots-1", "category": "garden_plots", "badge": "Garden Plot", "severity": "standard",
        "title": "A plot needs water", "detail": PLOT, "route": "#garden-plots", "created_at": "2026-01-01T00:00:00+00:00",
    }]


def count_plots():
    counted.append(PLOT)


def list_tool(_call):
    return {"ok": True, "plots": [PLOT]}, None


def clear_tool(_args, _user):
    return {"ok": True}, {"summary": "Cleared a plot", "route": "/app/garden-plots"}
