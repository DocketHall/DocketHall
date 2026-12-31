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


"""What the assistant can do with this module. The work is in ``ai_assistant/``."""

from ..ai_assistant import web_search
from ..registry.module_parts import AssistantTool

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="search_external_website",
        description="Search the configured external municipal websites for information not found in DocketHall "
                    "(such as services, forms, contacts, or notices hosted on the city's main website).",
        action=web_search.search_city_websites,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keywords or topic"},
                "site_url": {"type": "STRING", "description": "Optional specific configured website URL to search"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
        open_in_demo=False,
    ),
]
