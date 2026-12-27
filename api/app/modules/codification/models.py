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

"""What the city code endpoints accept, and what the public ones answer.

Only the fields listed in an answer are sent; see ``app.answers``.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ...bounded_types import RequiredText
from ...answers import PublicAnswer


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


class ChapterIn(BaseModel):
    code_prefix: RequiredText = Field(..., max_length=64)
    title: RequiredText = Field(..., max_length=250)
    description: str = Field("", max_length=4000)
    sort_order: int = 0
    is_published: bool = True


class ChapterPatch(BaseModel):
    code_prefix: RequiredText | None = Field(None, max_length=64)
    title: RequiredText | None = Field(None, max_length=250)
    description: str | None = Field(None, max_length=4000)
    sort_order: int | None = None
    is_published: bool | None = None


class SectionIn(BaseModel):
    chapter_id: int
    parent_id: int | None = None
    node_type: str = Field(default="section", max_length=32)
    section_number: RequiredText = Field(..., max_length=64)
    article: str = Field(default="", max_length=200)
    title: RequiredText = Field(..., max_length=300)
    summary: str = Field("", max_length=4000)
    body: str = Field("", max_length=500000)
    ordinance_ref: str = Field("", max_length=120)
    effective_date: str = Field(default="", max_length=40)
    source_pdf_url: str = Field(default="", max_length=2000)
    sort_order: int = 0
    is_published: bool = False


class SectionPatch(BaseModel):
    parent_id: int | None = None
    node_type: str | None = Field(None, max_length=32)
    section_number: RequiredText | None = Field(None, max_length=64)
    article: str | None = Field(None, max_length=200)
    title: RequiredText | None = Field(None, max_length=300)
    summary: str | None = Field(None, max_length=4000)
    body: str | None = Field(None, max_length=500000)
    ordinance_ref: str | None = Field(None, max_length=120)
    effective_date: str | None = Field(None, max_length=40)
    source_pdf_url: str | None = Field(None, max_length=2000)
    sort_order: int | None = None
    is_published: bool | None = None
    change_summary: str = Field("", max_length=500)
    # Whether City Code subscribers are emailed, if residents can see the change
    notify_subscribers: bool = True
    # The updated_at the editor loaded; a mismatch means someone else has saved since
    expected_updated_at: str | None = Field(None, max_length=64)
