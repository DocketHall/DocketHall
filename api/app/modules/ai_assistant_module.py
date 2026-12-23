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

"""AI Admin Assistant module definition."""
from .. import ai_assistant
from ..registry import CivicModule
from . import ai_assistant_tools

AI_ASSISTANT_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "permit_ai_reviews",
        ["id", "permit_id", "check_type", "model", "report", "created_by", "created_at"],
        set(),
        True,
    ),
    (
        "ai_daily_usage",
        ["usage_date", "prompt_tokens", "output_tokens", "request_count", "estimated_cost_usd", "updated_at"],
        set(),
        False,
    ),
]

MODULE = CivicModule(
    id="ai_assistant",
    position=120,
    name="Ask City Hall (AI)",
    description="Floating Gemini-powered chat assistant that answers questions from city documents and executes administrative actions across DocketHall.",
    routers=[],
    bootstrap=ai_assistant.ensure_ai_assistant_schema,
    permissions=[],
    features=[
        {
            "key": "public_front_page",
            "label": "Public Front Page Ask City Hall",
            "description": "Show a read-only AI assistant on the public homepage that answers questions using only published city code, finalized agendas, notices, directory, and FAQs.",
            "default": False,
        },
        {
            "key": "permit_completeness_check",
            "label": "Permit Completeness Check",
            "description": "Allow staff to run on-demand AI completeness checks on permits against City Code.",
            "default": True,
        },
        {
            "key": "permit_code_check",
            "label": "Permit City Code Check",
            "description": "Allow staff to run on-demand AI substantive City Code compliance checks on permits.",
            "default": True,
        },
        {
            "key": "permit_document_reading",
            "label": "Read Permit Attachments in AI Review",
            "description": "Allow AI Permit Review and the staff AI assistant to extract and evaluate text from uploaded PDF, Word (.docx), and text permit documents.",
            "default": False,
        },
    ],
    nav_groups=[],
    backup_tables=AI_ASSISTANT_BACKUP_TABLES,
    assistant_tools=ai_assistant_tools.TOOLS,
)
