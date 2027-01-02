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

"""What the staff screen sends about events."""
from __future__ import annotations

from pydantic import BaseModel, Field

from ...values.bounded_types import RequiredText
from .values import Repeats


class CalendarEventIn(BaseModel):
    title: RequiredText = Field(..., max_length=200)
    event_date: str = Field(..., max_length=20)
    start_time: str = Field("", max_length=32)
    end_time: str = Field("", max_length=32)
    location: str = Field("", max_length=200)
    category: str = Field("Community Event", max_length=100)
    description: str = Field("", max_length=5000)
    is_public: bool = True
    repeats: Repeats = ""
    repeats_until: str = Field("", max_length=20)


class CalendarEventPatch(BaseModel):
    title: RequiredText | None = Field(None, max_length=200)
    event_date: str | None = Field(None, max_length=20)
    start_time: str | None = Field(None, max_length=32)
    end_time: str | None = Field(None, max_length=32)
    location: str | None = Field(None, max_length=200)
    category: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=5000)
    is_public: bool | None = None
