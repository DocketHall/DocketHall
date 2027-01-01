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

from ....answers import Answer


class StaffPageOut(Answer):
    id: int
    slug: str
    title: str
    summary: str
    body: str
    category: str
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str
    updated_by: str


class SeededPagesOut(Answer):
    created: list[str]
    skipped: list[str]


class UpdatedPageOut(Answer):
    updated: bool
    id: int
