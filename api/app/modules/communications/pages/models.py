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

"""What the staff page and quick link endpoints accept."""
from pydantic import BaseModel, Field

from ....values.bounded_types import RequiredText


class PageIn(BaseModel):
    title: RequiredText = Field(..., max_length=200)
    slug: str = Field("", max_length=100)
    summary: str = Field("", max_length=1000)
    body: str = Field("", max_length=100000)
    category: str = Field("City Services", max_length=100)
    sort_order: int = 0
    is_public: bool = True


class PagePatch(BaseModel):
    title: RequiredText | None = Field(None, max_length=200)
    summary: str | None = Field(None, max_length=1000)
    body: str | None = Field(None, max_length=100000)
    category: str | None = Field(None, max_length=100)
    sort_order: int | None = None
    is_public: bool | None = None


class QuickLinkIn(BaseModel):
    label: RequiredText = Field(..., max_length=200)
    description: str = Field("", max_length=1000)
    url: RequiredText = Field(..., max_length=2048)
    sort_order: int = 0
    is_public: bool = True


class QuickLinkPatch(BaseModel):
    label: RequiredText | None = Field(None, max_length=200)
    description: str | None = Field(None, max_length=1000)
    url: RequiredText | None = Field(None, max_length=2048)
    sort_order: int | None = None
    is_public: bool | None = None
