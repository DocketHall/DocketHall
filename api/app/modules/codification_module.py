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

"""Municipal Codification module definition."""
from .. import codification
from ..codification import schema
from ..codification.adoption import CODE_ADOPTION
from ..codification.queries import CODE_CITATIONS
from ..codification.stored_pdfs import STORED_PDFS
from ..module_parts import AlertTopic, StoredFiles
from ..codification.sample import add_sample
from ..registry import CivicModule
from . import codification_parts as parts, codification_tools

CODIFICATION_BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "code_chapters",
        ["id", "code_prefix", "title", "description", "sort_order", "is_published"],
        set(),
        True,
    ),
    (
        "code_sections",
        [
            "id", "chapter_id", "parent_id", "node_type", "section_number", "article", "title", "summary", "body",
            "ordinance_ref", "effective_date", "source_pdf_url", "object_key",
            "sort_order", "is_published", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "code_revisions",
        [
            "id", "section_id", "ordinance_number", "effective_date",
            "change_summary", "previous_body", "new_body", "edited_by", "created_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="codification",
    position=40,
    public_cards=("codification",),
    public_paths={"codification": "/code"},
    name="City Code & Rules",
    description="Manage municipal code chapters, sections, amendments, and public City Code portal.",
    routers=[codification.router],
    bootstrap=codification.bootstrap,
    tables=schema.TABLES,
    stored_pdfs=STORED_PDFS,
    permissions=[
        {"key": "codification.manage", "label": "Manage City Code Chapters, Sections & Amendments"},
    ],
    nav_groups=[
        {
            "id": "codification-staff",
            "label": "City Code",
            "section_title": "Staff",
            "permission": "codification.manage",
            "items": [
                {"section": "codification-admin", "label": "City Code Editor", "permission": "codification.manage"},
            ],
        },
    ],
    backup_tables=CODIFICATION_BACKUP_TABLES,
    offers=(CODE_ADOPTION, CODE_CITATIONS),
    search=parts.search,
    alert_topics=[AlertTopic("codification", "City Code Updates", "Get notified when municipal code sections are added or amended.", "codification.manage")],
    stored_files=[
        StoredFiles("code_sections", "object_key", "City Code §{label} PDF", "COALESCE(NULLIF(section_number, ''), id::text)"),
    ],
    storage_folders={"codification": "City Code"},
    embedded_files=parts.embedded_files,
    embedded_folders=(parts.IMAGE_FOLDER,),
    content_tables={"code_chapters": "code_chapters"},
    add_samples=add_sample,
    assistant_tools=codification_tools.TOOLS,
)
