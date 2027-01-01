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
from ...registry.module_parts import AlertTopic, Alerts, BackupTable, EmbeddedFiles, Files, PublicCard, PublicSite, SavedCopies, StoredFiles
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from ...text.search_words import REFERENCE
from . import parts, routes, schema, tools
from .adoption import CODE_ADOPTION
from .queries import CODE_CITATIONS
from .sample import add_sample
from .stored_pdfs import STORED_PDFS

BACKUP_TABLES: list[BackupTable] = [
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
            "sort_order", "is_published", "updated_at", "file_stored_at",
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
    name="City Code & Rules",
    description="Manage municipal code chapters, sections, amendments, and public City Code portal.",
    position=40,
    routers=[routes.router],
    tables=schema.TABLES,
    add_defaults=schema.add_defaults,
    folded=(Folded(("0001",), None),),
    backup_tables=BACKUP_TABLES,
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
    rate_limits=[
        ("GET", "/api/codification/public/full.pdf", 10, 60),
        ("GET", "/api/codification/public", 60, 60),
        ("GET", "/api/codification/sections/*/pdf", 20, 60),
    ],
    long_texts=[
        (r"(POST|PATCH) /api/codification/sections(/[0-9]+(/reformat|/split)?)?", 4 * 1024 * 1024),
        # Every section of a reviewed import.
        (r"POST /api/codification/import-tree", 8 * 1024 * 1024),
    ],
    public=PublicSite(cards=(PublicCard("codification", "/code"),), search=parts.search, search_tier=REFERENCE),
    alerts=Alerts(
        topics=(AlertTopic("codification", "City Code Updates", "Get notified when municipal code sections are added or amended.", "codification.manage"),),
    ),
    files=Files(
        stored=(
            StoredFiles("code_sections", "object_key", "City Code §{label} PDF", "COALESCE(NULLIF(section_number, ''), id::text)"),
        ),
        folders={"codification": "City Code"},
        saved_copies=(SavedCopies(r"^codification/full_code/(\d+)_[a-f0-9]+\.pdf$", "code_chapters", "Full City Code PDF"),),
        embedded=EmbeddedFiles(find=parts.embedded_files, folders=(parts.IMAGE_FOLDER,)),
        pdfs=STORED_PDFS,
    ),
    content_tables=("code_chapters",),
    add_samples=add_sample,
    assistant_tools=tools.TOOLS,
    offers=(CODE_ADOPTION, CODE_CITATIONS),
)
