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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ...answers import LEFT_OUT, Answer
from .models import CodeChapterOut
from .values import NodeType


class BulkSectionFailureOut(Answer):
    id: int
    section_number: str
    error: str


class BulkSectionResultOut(Answer):
    action: str
    affected: int
    skipped: int
    children_created: int
    children_updated: int
    ocr_used_count: int
    failed: list[BulkSectionFailureOut]
    warnings: list[str] = LEFT_OUT


class ImportFailureOut(Answer):
    filename: str
    error: str


class ImportedSectionOut(Answer):
    section_number: str
    node_type: NodeType
    article: str
    title: str
    summary: str
    body: str
    ordinance_ref: str
    effective_date: str | None
    subsection_count: int
    body_length: int
    body_preview: str
    source_filename: str
    children: list[ImportedSectionOut]
    source_ref: str = LEFT_OUT
    text_incomplete: bool = LEFT_OUT


class ImportedChapterOut(Answer):
    code_prefix: str
    title: str
    sections: list[ImportedSectionOut]


class CodePdfImportOut(Answer):
    mode: str
    files_processed: int
    total_sections: int = LEFT_OUT
    total_nodes: int = LEFT_OUT
    ocr_files: int
    ocr_pages: int
    chapters: list[ImportedChapterOut] = LEFT_OUT
    warnings: list[str]
    failed: list[ImportFailureOut]
    chapters_created: int = LEFT_OUT
    sections_created: int = LEFT_OUT
    sections_updated: int = LEFT_OUT
    sections_skipped: int = LEFT_OUT
    children_created: int = LEFT_OUT
    children_updated: int = LEFT_OUT
    published_skipped: int = LEFT_OUT


class CodeTreeImportOut(Answer):
    mode: str
    chapters_created: int
    sections_created: int
    sections_updated: int
    sections_skipped: int
    children_created: int
    children_updated: int
    warnings: list[str]
    published_skipped: int


class UrlImportFailureOut(Answer):
    url: str
    filename: str
    error: str


class CodeUrlImportOut(Answer):
    mode: str
    files_processed: int
    total_sections: int
    total_nodes: int
    ocr_files: int
    ocr_pages: int
    chapters: list[ImportedChapterOut]
    warnings: list[str]
    failed: list[UrlImportFailureOut]


class LinkedPdfSyncOut(Answer):
    total: int
    next_offset: int | None
    warnings: list[str]
    imported: int
    children_created: int
    children_updated: int
    ocr_used_count: int
    reformatted: int
    skipped: int
    failed: list[BulkSectionFailureOut]


class CodeAdminOut(Answer):
    chapters: list[CodeChapterOut]


class CodeSectionAddedOut(Answer):
    id: int
    section_number: str
    title: str
    parent_id: int | None
    node_type: NodeType
    is_published: bool
    updated_at: str
    warnings: list[str]


class SavedCodeSectionOut(Answer):
    id: int
    chapter_id: int
    parent_id: int | None
    node_type: NodeType
    section_number: str
    article: str
    title: str
    summary: str
    body: str
    ordinance_ref: str
    effective_date: str | None
    source_pdf_url: str
    sort_order: int
    is_published: bool
    updated_at: str
    has_uploaded_pdf: bool
    changed_fields: list[str]
    warnings: list[str]
    subscribers_emailed: bool


class SectionImageOut(Answer):
    url: str
    filename: str
    content_type: str


class SectionPdfOut(Answer):
    ok: bool
    has_uploaded_pdf: bool
    extracted: bool
    pages: int
    used_ocr: bool
    ocr_pages: list[int]
    unread_pages: list[int]
    warnings: list[str]
    text_kept: bool
    children_created: int
    body: str
    updated_at: str
    ordinance_ref: str
    effective_date: str | None


class SectionRevisionOut(Answer):
    id: int
    ordinance_number: str
    effective_date: str | None
    change_summary: str
    previous_body: str
    new_body: str
    edited_by: str
    created_at: str


class SectionPdfTextOut(Answer):
    text: str
    pages: int
    used_ocr: bool
    ocr_pages: list[int]
    unread_pages: list[int]
    warnings: list[str]
    ordinance_ref: str
    effective_date: str | None
    subsection_count: int


class SectionReformattedOut(Answer):
    id: int
    body: str
    ordinance_ref: str
    effective_date: str | None
    subsection_count: int
    updated_at: str
    applied: bool


class SplitOffSectionOut(Answer):
    section_number: str
    title: str
    body_length: int


class SectionSplitOut(Answer):
    id: int
    scheme: str
    preamble: str
    ordinance_ref: str
    effective_date: str | None
    children_count: int
    children: list[SplitOffSectionOut]
    children_created: int
    children_updated: int
    updated_at: str
    applied: bool


class DiscoveredPdfOut(Answer):
    url: str
    filename: str
    link_text: str
    chapter_prefix: str
    section_number: str
    title: str


class DiscoveredPdfsOut(Answer):
    page_title: str
    items: list[DiscoveredPdfOut]
    warnings: list[str]


class SavedChapterOut(Answer):
    """A chapter without its sections."""

    id: int
    code_prefix: str
    title: str
    description: str
    sort_order: int
    is_published: bool
