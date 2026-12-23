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

"""What the public city code endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer


class CodeSectionOut(PublicAnswer):
    """A section and the ones under it. ``matched`` is only there for a search."""

    id: int
    chapter_id: int
    parent_id: int | None
    node_type: str
    section_number: str | None
    article: str
    title: str | None
    summary: str | None
    body: str | None
    ordinance_ref: str | None
    effective_date: str | None
    source_pdf_url: str | None
    has_uploaded_pdf: bool
    sort_order: int | None
    is_published: bool
    updated_at: str | None
    parent_pdf_section_id: int | None
    descendant_count: int
    children: list[CodeSectionOut]
    matched: bool | None = None


class CodeChapterOut(PublicAnswer):
    id: int
    code_prefix: str | None
    title: str | None
    description: str | None
    sort_order: int | None
    is_published: bool
    sections: list[CodeSectionOut]


class CodeOut(PublicAnswer):
    chapters: list[CodeChapterOut]
