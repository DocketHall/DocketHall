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

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from .answers import Answer


class ContactOut(Answer):
    id: int
    name: str | None
    title_role: str | None
    department: str | None
    email: str | None
    phone: str | None
    office_hours: str | None
    notes: str | None
    is_elected: bool
    sort_order: int | None
    is_public: bool
    created_at: str | None


class FaqOut(Answer):
    id: int
    question: str | None
    answer: str | None
    category: str | None
    sort_order: int | None
    is_public: bool
    created_at: str | None
    updated_at: str | None


class ResourceOut(Answer):
    id: int
    name: str | None
    category: str | None
    description: str | None
    address: str | None
    phone: str | None
    email: str | None
    website_url: str | None
    hours: str | None
    is_featured: bool
    sort_order: int | None
    is_public: bool
    created_at: str | None
    updated_at: str | None


class BoardMemberOut(Answer):
    id: int
    board_name: str | None
    seat_name: str | None
    member_name: str | None
    email: str | None
    term_start: str | None
    term_end: str | None
    is_vacant: bool
    is_public: bool
    sort_order: int | None
    notes: str | None
    created_at: str | None


class LocationOut(Answer):
    id: int
    name: str | None
    category: str | None
    description: str | None
    address: str | None
    hours: str | None
    phone: str | None
    email: str | None
    website_url: str | None
    amenities: str | None
    ada_accessible: bool
    latitude: float | None
    longitude: float | None
    sort_order: int | None
    is_public: bool
    created_at: str | None
    updated_at: str | None


class PublicDirectoryOut(Answer):
    contacts: list[ContactOut]
    faqs: list[FaqOut]
    resources: list[ResourceOut]
    boards: list[BoardMemberOut]
    locations: list[LocationOut]
