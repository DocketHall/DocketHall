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

"""What the assistant can do with this module. The work is in ``handlers.py``."""

from ...registry.module_parts import AssistantTool, PublicSection
from . import handlers

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="list_spot_rentals",
        description="List the numbered spots the city rents from a diagram, such as boat or kayak racks and docks: "
                    "what they are, the price, when sales open and close, the dates of use and the page to rent one.",
        handler=handlers.list_spot_rentals_tool,
        permissions=(),
        parameters={"type": "OBJECT", "properties": {}},
        changes_data=False,
        public=True,
        public_section=PublicSection("reservations", staff=("calendar.manage",), owner="reservations"),
    ),
]
