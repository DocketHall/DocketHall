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

"""What the public help guide endpoint answers, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ..answers import PublicAnswer


class PublicGuideOut(PublicAnswer):
    slug: str
    title: str
    category: str
    audience: str
    sort_order: int
    body: str
    is_published: bool
    routes: list[str]
    updated_at: str | None
