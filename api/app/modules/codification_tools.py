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


"""What the assistant can do with this module. The work is in ``codification_handlers.py``."""

from ..module_parts import AssistantTool, PublicSection, RecordToChange
from ..tool_helpers import rest_action
from . import codification_handlers as handlers

SECTION = PublicSection("codification", staff=("codification.manage",))

TOOLS: list[AssistantTool] = [
    AssistantTool(
        name="search_city_code",
        description="Search the Municipal City Code by keyword(s) or section number. Returns matching sections with their chapter, parent topic, and text. Always check the chapter/parent to ensure a section applies (e.g. don't cite Floodplain § 405 for general zoning unless floodplain is relevant), and cite the exact section_number returned.",
        handler=handlers.search_city_code_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keyword(s) or section number (e.g. '605.020', 'dogs', 'fence')"},
            },
            "required": ["query"],
        },
        changes_data=False,
        public=True,
        public_section=SECTION,
    ),
    AssistantTool(
        name="get_city_code_section",
        description="Fetch the full text of a specific Municipal City Code section by section_number.",
        handler=handlers.get_city_code_section_tool,
        permissions=(),
        parameters={
            "type": "OBJECT",
            "properties": {
                "section_number": {"type": "STRING", "description": "Exact section number (e.g. '605.020')"},
            },
            "required": ["section_number"],
        },
        changes_data=False,
        public=True,
        public_section=SECTION,
    ),
    AssistantTool(
        name="create_code_chapter",
        description="Create a new Municipal City Code chapter/title.",
        action=rest_action("create_code_chapter", handlers.create_code_chapter_tool),
        permissions=("codification.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "code_prefix": {"type": "STRING", "description": "Chapter/Title prefix (e.g. 'Title 6' or 'Ch. 12')"},
                "title": {"type": "STRING", "description": "Chapter title"},
                "description": {"type": "STRING", "description": "Optional chapter description"},
                "is_published": {"type": "BOOLEAN", "description": "Publish publicly. Only true when the user asked to publish it (default false)"},
            },
            "required": ["code_prefix", "title"],
        },
        title=lambda a: f"Create code chapter {a.get('code_prefix', '')}: {a.get('title', '')}",
        publishes="is_published",
    ),
    AssistantTool(
        name="create_code_section",
        description="Create a new Municipal City Code section inside a chapter.",
        action=rest_action("create_code_section", handlers.create_code_section_tool),
        permissions=("codification.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "chapter_id": {"type": "INTEGER", "description": "Chapter ID"},
                "section_number": {"type": "STRING", "description": "Section number (e.g. '6.04.010')"},
                "title": {"type": "STRING", "description": "Section title"},
                "body": {"type": "STRING", "description": "Section legal text"},
                "summary": {"type": "STRING", "description": "Plain-language summary"},
                "ordinance_ref": {"type": "STRING", "description": "Adopting ordinance reference"},
                "is_published": {"type": "BOOLEAN", "description": "Publish publicly. Only true when the user asked to publish it (default false)"},
            },
            "required": ["chapter_id", "section_number", "title", "body"],
        },
        title=lambda a: f"Create code section {a.get('section_number', '')}: {a.get('title', '')}",
        publishes="is_published",
    ),
    AssistantTool(
        name="update_code_section",
        description="Amend or update an existing Municipal City Code section.",
        action=rest_action("update_code_section", handlers.update_code_section_tool),
        permissions=("codification.manage",),
        parameters={
            "type": "OBJECT",
            "properties": {
                "section_id": {"type": "INTEGER", "description": "Code section ID"},
                "section_number": {"type": "STRING", "description": "Section number if section_id is unknown"},
                "title": {"type": "STRING", "description": "Updated title"},
                "body": {"type": "STRING", "description": "Updated legal text"},
                "summary": {"type": "STRING", "description": "Updated summary"},
                "ordinance_ref": {"type": "STRING", "description": "Amending ordinance reference"},
                "is_published": {"type": "BOOLEAN", "description": "Publish or unpublish"},
            },
        },
        title=lambda a: f"Update code section {a.get('section_number') or '#' + str(a.get('section_id', ''))}",
        changes=RecordToChange("code_sections", "section_id", "title", "is_published", "is_published", name_column="section_number", name_arg="section_number"),
    ),
]
