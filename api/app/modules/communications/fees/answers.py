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
"""What the fee endpoints answer. See ``app/answers/__init__.py``."""
from __future__ import annotations

from ....answers import Answer, PublicAnswer


class PublicFeeOut(PublicAnswer):
    name: str
    fee: str
    note: str
    # The page where it is charged, or "".
    path: str


class PublicFeeGroupOut(PublicAnswer):
    title: str
    lines: list[PublicFeeOut]


class PublicFeesOut(PublicAnswer):
    groups: list[PublicFeeGroupOut]


class CityFeeOut(Answer):
    id: int
    category: str
    name: str
    fee: str
    note: str
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str
