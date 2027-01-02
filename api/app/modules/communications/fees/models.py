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
"""What the staff fee endpoints accept."""
from pydantic import BaseModel, Field

from ....values.bounded_types import RequiredText


class FeeIn(BaseModel):
    category: str = Field("", max_length=100)
    name: RequiredText = Field(..., max_length=200)
    # Words, because a fee may be "25 cents a page" or "Actual cost".
    fee: RequiredText = Field(..., max_length=200)
    note: str = Field("", max_length=1000)
    sort_order: int = 0
    is_public: bool = True


class FeePatch(BaseModel):
    category: str | None = Field(None, max_length=100)
    name: RequiredText | None = Field(None, max_length=200)
    fee: RequiredText | None = Field(None, max_length=200)
    note: str | None = Field(None, max_length=1000)
    sort_order: int | None = None
    is_public: bool | None = None
