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
from app.module_parts import AlertTopic, AssistantTool, DeadlineRule, PublicPage
from app.migrations import Migration
from app.registry import CivicModule

from . import parts, routes

BACKUP_TABLES = [("garden_plots", ["id", "name", "size_sq_ft"], set(), True)]

MIGRATIONS = (
    Migration("0001", "garden_plots", "CREATE TABLE garden_plots (id SERIAL PRIMARY KEY, name TEXT NOT NULL)"),
    Migration("0002", "plot_sizes", "ALTER TABLE garden_plots ADD COLUMN size_sq_ft INTEGER NOT NULL DEFAULT 100"),
)

MODULE = CivicModule(
    id="garden_plots",
    name="Garden Plots",
    city_only=True,
    description="Residents look after a plot in the community garden.",
    routers=[routes.router],
    migrations=MIGRATIONS,
    backup_tables=BACKUP_TABLES,
    permissions=[{"key": "garden_plots.manage", "label": "Manage Garden Plots"}],
    features=[{"key": "waitlist", "label": "Waiting List", "description": "Keep a list for full gardens.", "default": True, "routes": [r"^/api/garden-plots/waitlist(/|$)"]}],
    public_page=PublicPage("Garden Plots", "Look after a plot in the community garden.", "See the Gardens", category="city_info"),
    search=parts.search,
    public_figures=parts.public_figures,
    deadlines=[DeadlineRule("plot_weeding", "Plots to Weed", 7, 2, "garden_plots.manage", "#garden-plots", parts.plots_to_weed)],
    alert_topics=[AlertTopic("garden_plots", "Garden News", "Hear about new plots.", "garden_plots.manage")],
    webhook_events={"garden_plot.requested": "Garden Plot Requested"},
    account_items=parts.account_items,
    action_items=parts.action_items,
    alert_groups=("garden_plots",),
    own_events=("garden_plots_", "garden_plot."),
    daily_jobs={"count_plots": parts.count_plots},
    minute_jobs={"open_gardens": parts.count_plots},
    queue_jobs={"water_plots": lambda _should_stop: parts.count_plots()},
    rate_limits=[("GET", "/api/garden-plots/public", 7, 60)],
    public_uploads=[(r"^/api/garden-plots/public/photo$", 5 * 1024 * 1024)],
    assistant_tools=[
        AssistantTool("list_garden_plots", "List the garden plots.", ("garden_plots.manage",), parts.list_tool, changes_data=False),
        AssistantTool("clear_garden_plot", "Clear a garden plot.", ("garden_plots.manage",), parts.clear_tool, title=lambda a: f"Clear plot {a.get('name', '')}"),
    ],
    offers=(parts.PLOT_NAMES,),
    nav_groups=[{
        "id": "garden-plots-staff",
        "label": "Garden Plots",
        "section_title": "Staff",
        "permission": "garden_plots.manage",
        "items": [{"section": "garden-plots", "label": "Plots", "permission": "garden_plots.manage"}],
    }],
)
