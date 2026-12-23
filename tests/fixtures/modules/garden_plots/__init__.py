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
from app.registry import CivicModule

from . import routes

MODULE = CivicModule(
    id="garden_plots",
    name="Garden Plots",
    city_only=True,
    description="Residents look after a plot in the community garden.",
    routers=[routes.router],
    permissions=[{"key": "garden_plots.manage", "label": "Manage Garden Plots"}],
    features=[{"key": "waitlist", "label": "Waiting List", "description": "Keep a list for full gardens.", "default": True}],
    nav_groups=[{
        "id": "garden-plots-staff",
        "label": "Garden Plots",
        "section_title": "Staff",
        "permission": "garden_plots.manage",
        "items": [{"section": "garden-plots", "label": "Plots", "permission": "garden_plots.manage"}],
    }],
)
