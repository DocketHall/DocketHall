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
from .terms import TermState


class DirectoryContactOut(Answer):
    id: int
    name: str
    title_role: str
    department: str
    email: str
    phone: str
    office_hours: str
    notes: str
    is_elected: bool
    sort_order: int
    is_public: bool
    created_at: str


class StaffBoardMemberOut(Answer):
    id: int
    board_name: str
    seat_name: str
    member_name: str
    email: str
    term_start: str
    term_end: str
    term_state: TermState
    is_vacant: bool
    is_public: bool
    sort_order: int
    notes: str
    created_at: str
