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

"""What the public page endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ....answers import PublicAnswer


class PublicPageOut(PublicAnswer):
    id: int
    slug: str | None
    title: str | None
    summary: str | None
    body: str | None
    category: str | None
    sort_order: int | None
    is_public: bool
    created_at: str | None
    updated_at: str | None
    shows_test_results: bool = False


class QuickLinkOut(PublicAnswer):
    id: int
    label: str | None
    description: str | None
    url: str | None
    sort_order: int | None
    is_public: bool
    created_at: str | None


class PublicPagesOut(PublicAnswer):
    pages: list[PublicPageOut]
    quick_links: list[QuickLinkOut]


class CriterionResultOut(PublicAnswer):
    id: str
    title: str
    level: str
    new_in_2_2: bool
    result: str
    tested: list[str]
    places: int
    note: str


class PdfCriterionResultOut(PublicAnswer):
    id: str
    title: str
    level: str
    new_in_2_2: bool
    result: str
    note: str


class PdfResultsOut(PublicAnswer):
    tested_on: str
    kinds: list[str]
    criteria: list[PdfCriterionResultOut]


class AccessibilityResultsOut(PublicAnswer):
    tested_on: str
    criteria: list[CriterionResultOut]
    pdf: PdfResultsOut
