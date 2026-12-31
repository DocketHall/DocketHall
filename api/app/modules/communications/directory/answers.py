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

"""What the public directory endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from ....answers import PublicAnswer


class ContactOut(PublicAnswer):
    id: int
    name: str
    title_role: str
    department: str
    email: str
    phone: str
    office_hours: str
    is_elected: bool
    sort_order: int
    is_public: bool
    created_at: str


class FaqOut(PublicAnswer):
    id: int
    question: str
    answer: str
    category: str
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str


class ResourceOut(PublicAnswer):
    id: int
    name: str
    category: str
    description: str
    address: str
    phone: str
    email: str
    website_url: str
    hours: str
    is_featured: bool
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str


class BoardMemberOut(PublicAnswer):
    id: int
    board_name: str
    seat_name: str
    member_name: str
    term_start: str | None
    term_end: str | None
    is_vacant: bool
    is_public: bool
    sort_order: int
    created_at: str


class LocationOut(PublicAnswer):
    id: int
    name: str
    category: str
    description: str
    address: str
    hours: str
    phone: str
    email: str
    website_url: str
    amenities: str
    ada_accessible: bool
    latitude: float | None
    longitude: float | None
    sort_order: int
    is_public: bool
    created_at: str
    updated_at: str


class PublicDirectoryOut(PublicAnswer):
    contacts: list[ContactOut]
    faqs: list[FaqOut]
    resources: list[ResourceOut]
    boards: list[BoardMemberOut]
    locations: list[LocationOut]
