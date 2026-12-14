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

"""Reusable bounded Pydantic field types to prevent unbounded input DoS."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

ShortStr = Annotated[str, Field(max_length=128)]
NameStr = Annotated[str, Field(max_length=256)]
TitleStr = Annotated[str, Field(max_length=512)]
UrlStr = Annotated[str, Field(max_length=2048)]
EmailStr = Annotated[str, Field(max_length=320)]
TextStr = Annotated[str, Field(max_length=10_000)]
LongTextStr = Annotated[str, Field(max_length=100_000)]

BoundedStrList = Annotated[list[ShortStr], Field(max_length=100)]
BoundedUrlList = Annotated[list[UrlStr], Field(max_length=100)]
