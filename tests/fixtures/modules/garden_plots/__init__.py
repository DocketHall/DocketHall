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
from app.module_parts import AssistantTool, PublicPage
from app.registry import CivicModule

from . import parts, routes

MODULE = CivicModule(
    id="garden_plots",
    name="Garden Plots",
    city_only=True,
    description="Residents look after a plot in the community garden.",
    routers=[routes.router],
    permissions=[{"key": "garden_plots.manage", "label": "Manage Garden Plots"}],
    features=[{"key": "waitlist", "label": "Waiting List", "description": "Keep a list for full gardens.", "default": True, "routes": [r"^/api/garden-plots/waitlist(/|$)"]}],
    public_page=PublicPage("Garden Plots", "Look after a plot in the community garden.", "See the Gardens", category="city_info"),
    search=parts.search,
    account_items=parts.account_items,
    action_items=parts.action_items,
    has_alerts=True,
    daily_jobs={"count_plots": parts.count_plots},
    minute_jobs={"open_gardens": parts.count_plots},
    rate_limits=[("GET", "/api/garden-plots/public", 7, 60)],
    public_uploads=[(r"^/api/garden-plots/public/photo$", 5 * 1024 * 1024)],
    assistant_tools=[
        AssistantTool("list_garden_plots", "List the garden plots.", parts.list_tool, ("garden_plots.manage",), changes_data=False),
        AssistantTool("clear_garden_plot", "Clear a garden plot.", parts.clear_tool, ("garden_plots.manage",)),
    ],
    nav_groups=[{
        "id": "garden-plots-staff",
        "label": "Garden Plots",
        "section_title": "Staff",
        "permission": "garden_plots.manage",
        "items": [{"section": "garden-plots", "label": "Plots", "permission": "garden_plots.manage"}],
    }],
)
