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

"""How each kind of directory entry is shown."""
from ....values.dates import day_text
from ....db.rows import Row


def contact(r: Row) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "title_role": r["title_role"],
        "department": r["department"],
        "email": r["email"],
        "phone": r["phone"],
        "office_hours": r["office_hours"],
        "notes": r["notes"],
        "is_elected": bool(r["is_elected"]),
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


def faq(r: Row) -> dict:
    return {
        "id": r["id"],
        "question": r["question"],
        "answer": r["answer"],
        "category": r["category"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def resource(r: Row) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "category": r["category"],
        "description": r["description"],
        "address": r["address"],
        "phone": r["phone"],
        "email": r["email"],
        "website_url": r["website_url"],
        "hours": r["hours"],
        "is_featured": bool(r["is_featured"]),
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def seat(r: Row) -> dict:
    return {
        "id": r["id"],
        "board_name": r["board_name"],
        "seat_name": r["seat_name"],
        "member_name": r["member_name"],
        "email": r["email"],
        "term_start": day_text(r["term_start"]),
        "term_end": day_text(r["term_end"]),
        "is_vacant": bool(r["is_vacant"]),
        "is_public": bool(r["is_public"]),
        "sort_order": r["sort_order"],
        "notes": r["notes"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    }


def location(r: Row) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "category": r["category"],
        "description": r["description"],
        "address": r["address"],
        "hours": r["hours"],
        "phone": r["phone"],
        "email": r["email"],
        "website_url": r["website_url"],
        "amenities": r["amenities"],
        "ada_accessible": bool(r["ada_accessible"]),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "sort_order": r["sort_order"],
        "is_public": bool(r["is_public"]),
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }
