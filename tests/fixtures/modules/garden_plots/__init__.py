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

"""A made-up module that only one city would want. See tests/platform/test_adding_a_module.py.

If adding something here needs a change to a shared file under api/app, the module is not pluggable.
"""
from app.registry.module_parts import (
    Account, AlertTopic, Alerts, AssistantTool, BellItems, DeadlineRule, Jobs, PublicPage, PublicSite,
)
from app.migrations import Migration
from app.registry import CivicModule
from app.registry.tool_helpers import rest_action

from . import parts, routes

BACKUP_TABLES = [("garden_plots", ["id", "name", "size_sq_ft"], set(), True)]

TABLES = "CREATE TABLE garden_plots (id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL);"

MIGRATIONS = (
    Migration("0001", "plot_sizes", "ALTER TABLE garden_plots ADD COLUMN size_sq_ft INTEGER NOT NULL DEFAULT 100"),
)

MODULE = CivicModule(
    id="garden_plots",
    name="Garden Plots",
    description="Residents look after a plot in the community garden.",
    city_only=True,
    routers=[routes.router],
    tables=TABLES,
    migrations=MIGRATIONS,
    backup_tables=BACKUP_TABLES,
    permissions=[{"key": "garden_plots.manage", "label": "Manage Garden Plots"}],
    features=[{"key": "waitlist", "label": "Waiting List", "description": "Keep a list for full gardens.", "default": True, "routes": [r"^/api/garden-plots/waitlist(/|$)"]}],
    nav_groups=[{
        "id": "garden-plots-staff",
        "label": "Garden Plots",
        "section_title": "Staff",
        "permission": "garden_plots.manage",
        "items": [{"section": "garden-plots", "label": "Plots", "permission": "garden_plots.manage"}],
    }],
    rate_limits=[("GET", "/api/garden-plots/public", 7, 60)],
    public_uploads=[(r"^/api/garden-plots/public/photo$", 5 * 1024 * 1024)],
    public=PublicSite(
        page=PublicPage("Garden Plots", "Look after a plot in the community garden.", "See the Gardens", category="city_info"),
        search=parts.search,
        figures=parts.public_figures,
    ),
    account=Account(items=parts.account_items),
    alerts=Alerts(
        topics=(AlertTopic("garden_plots", "Garden News", "Hear about new plots.", "garden_plots.manage"),),
        groups=("garden_plots",),
        webhooks={"garden_plot.requested": "Garden Plot Requested"},
        own_events=("garden_plots_", "garden_plot."),
        bell=BellItems(parts.action_items),
        deadlines=(DeadlineRule("plot_weeding", "Plots to Weed", 7, 2, "garden_plots.manage", lambda _plot: "#garden-plots", parts.plots_to_weed),),
    ),
    jobs=Jobs(
        daily={"count_plots": parts.count_plots},
        minute={"open_gardens": parts.count_plots},
        queue={"water_plots": lambda _should_stop: parts.count_plots()},
    ),
    assistant_tools=[
        AssistantTool("list_garden_plots", "List the garden plots.", ("garden_plots.manage",), parts.list_tool, changes_data=False),
        AssistantTool(
            "clear_garden_plot", "Clear a garden plot.", ("garden_plots.manage",),
            action=rest_action("clear_garden_plot", parts.clear_tool), title=lambda a: f"Clear plot {a.get('name', '')}",
        ),
    ],
    offers=(parts.PLOT_NAMES,),
)
