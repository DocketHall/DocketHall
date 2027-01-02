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

from ...answers import LEFT_OUT, Answer


class CalendarEventOut(Answer):
    id: int
    title: str
    event_date: str
    start_time: str
    end_time: str
    location: str
    category: str
    description: str
    is_public: bool
    created_by: str
    created_at: str
    # Whether it was added with others because it repeats.
    in_series: bool = LEFT_OUT
    rental_warning: str = LEFT_OUT
    how_many_added: int = LEFT_OUT
