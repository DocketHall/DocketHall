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

"""The SQL behind the city directory: contacts, FAQs, community resources, board seats and places.

The assistant uses it too. Callers check permission and input, and write their own audit entry.
"""
from __future__ import annotations

from datetime import date

from ....text.search_words import containing, each_word
from ....registry.notification_items import Bell
from ....registry.offers import CityDepartments
from ....saving.writes import NOW, insert_row, update_row
from ....db.rows import Conn, Row, returned_row

CONTACT_COLS = (
    "id, name, title_role, department, email, phone, office_hours, notes, is_elected, sort_order, is_public, created_at"
)
FAQ_COLS = "id, question, answer, category, sort_order, is_public, created_at, updated_at"
RESOURCE_COLS = (
    "id, name, category, description, address, phone, email, website_url, hours, "
    "is_featured, sort_order, is_public, created_at, updated_at"
)
SEAT_COLS = (
    "id, board_name, seat_name, member_name, email, term_start, term_end, "
    "is_vacant, is_public, sort_order, notes, created_at"
)
LOCATION_COLS = (
    "id, name, category, description, address, hours, phone, email, website_url, "
    "amenities, ada_accessible, latitude, longitude, sort_order, is_public, created_at, updated_at"
)


# ------------------------------------------------------------------ contacts


def public_contacts(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {CONTACT_COLS} FROM city_directory_entries "
        "WHERE is_public = TRUE AND concat_ws(' ', name, title_role, department, email) ILIKE ALL(%(q)s) "
        "ORDER BY is_elected DESC, sort_order ASC, name ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "limit": limit, "offset": offset},
    ).fetchall()


def all_contacts(conn: Conn) -> list[Row]:
    return conn.execute(
        f"SELECT {CONTACT_COLS} FROM city_directory_entries ORDER BY is_elected DESC, sort_order ASC, name ASC"
    ).fetchall()


def find_contacts(conn: Conn, search: str, *, public_only: bool, limit: int) -> list[Row]:
    """Contacts by name, role or department, for the assistant."""
    return conn.execute(
        "SELECT id, name, title_role, department, email, phone, office_hours, is_elected FROM city_directory_entries "
        "WHERE (is_public = TRUE OR NOT %(public_only)s) "
        "AND concat_ws(' ', name, title_role, department) ILIKE ALL(%(q)s) "
        "ORDER BY is_elected DESC, sort_order ASC, id ASC LIMIT %(limit)s",
        {"public_only": public_only, "q": each_word(search), "limit": limit},
    ).fetchall()


def contacts_named(conn: Conn, name: str) -> list[Row]:
    """Up to two contacts with exactly this name, whatever the capitals."""
    return conn.execute(
        "SELECT id FROM city_directory_entries WHERE LOWER(trim(name)) = LOWER(trim(%s)) LIMIT 2", (name,)
    ).fetchall()


def insert_contact(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_directory_entries", values, CONTACT_COLS)


def update_contact(conn: Conn, contact_id: int, changes: dict, returning: str = CONTACT_COLS) -> Row | None:
    return update_row(conn, "city_directory_entries", changes, {"id": contact_id}, returning)


def delete_contact(conn: Conn, contact_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_directory_entries WHERE id = %s RETURNING id, name", (contact_id,)).fetchone()


# ------------------------------------------------------------------ FAQs


def public_faqs(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {FAQ_COLS} FROM city_faqs "
        "WHERE is_public = TRUE AND concat_ws(' ', question, answer, category) ILIKE ALL(%(q)s) "
        "ORDER BY category ASC, sort_order ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "limit": limit, "offset": offset},
    ).fetchall()


def all_faqs(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {FAQ_COLS} FROM city_faqs ORDER BY category ASC, sort_order ASC, id ASC").fetchall()


def faqs_mentioning(conn: Conn, words: list[str], *, public_only: bool, limit: int) -> list[Row]:
    """FAQs with any of these words in the question or the answer, for the assistant. An empty word is in them all."""
    return conn.execute(
        "SELECT id, question, answer, category, is_public FROM city_faqs "
        "WHERE (is_public = TRUE OR NOT %(public_only)s) "
        "AND concat_ws(' ', question, answer) ILIKE ANY(%(words)s) "
        "ORDER BY sort_order ASC, id ASC LIMIT %(limit)s",
        {"public_only": public_only, "words": [containing(word) for word in words], "limit": limit},
    ).fetchall()


def lock_faq(conn: Conn, faq_id: int) -> Row | None:
    return conn.execute("SELECT is_public FROM city_faqs WHERE id = %s FOR UPDATE", (faq_id,)).fetchone()


def insert_faq(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_faqs", values, FAQ_COLS)


def update_faq(conn: Conn, faq_id: int, changes: dict, returning: str = FAQ_COLS) -> Row | None:
    return update_row(conn, "city_faqs", {**changes, "updated_at": NOW}, {"id": faq_id}, returning)


def delete_faq(conn: Conn, faq_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_faqs WHERE id = %s RETURNING id, question", (faq_id,)).fetchone()


# ------------------------------------------------------------------ community resources


def public_resources(conn: Conn, search: str, category: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {RESOURCE_COLS} FROM city_community_resources "
        "WHERE is_public = TRUE AND (%(category)s = '' OR category = %(category)s) "
        "AND concat_ws(' ', name, category, description, address) ILIKE ALL(%(q)s) "
        "ORDER BY is_featured DESC, sort_order ASC, name ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "category": category, "limit": limit, "offset": offset},
    ).fetchall()


def all_resources(conn: Conn) -> list[Row]:
    return conn.execute(
        f"SELECT {RESOURCE_COLS} FROM city_community_resources ORDER BY is_featured DESC, sort_order ASC, name ASC"
    ).fetchall()


def insert_resource(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_community_resources", values, RESOURCE_COLS)


def update_resource(conn: Conn, resource_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_community_resources", {**changes, "updated_at": NOW}, {"id": resource_id}, RESOURCE_COLS)


def delete_resource(conn: Conn, resource_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM city_community_resources WHERE id = %s RETURNING id, name", (resource_id,)
    ).fetchone()


# ------------------------------------------------------------------ board and commission seats


def public_seats(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {SEAT_COLS} FROM city_board_members "
        "WHERE is_public = TRUE AND concat_ws(' ', board_name, seat_name, member_name) ILIKE ALL(%(q)s) "
        "ORDER BY board_name ASC, sort_order ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "limit": limit, "offset": offset},
    ).fetchall()


def all_seats(conn: Conn) -> list[Row]:
    return conn.execute(
        f"SELECT {SEAT_COLS} FROM city_board_members ORDER BY board_name ASC, sort_order ASC, id ASC"
    ).fetchall()


def terms_ending_by(bell: Bell, last: date) -> list[Row]:
    """Seats that somebody holds and whose term ends by that day or has ended, the latest first."""
    return bell.rows_waiting(
        f"SELECT {SEAT_COLS} FROM city_board_members WHERE NOT is_vacant AND term_end <= %s ORDER BY term_end DESC, id", (last,)
    )


def insert_seat(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_board_members", values, SEAT_COLS)


def update_seat(conn: Conn, seat_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_board_members", changes, {"id": seat_id}, SEAT_COLS)


def delete_seat(conn: Conn, seat_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM city_board_members WHERE id = %s RETURNING id, board_name, seat_name, member_name", (seat_id,)
    ).fetchone()


# ------------------------------------------------------------------ parks, buildings and other places


def public_locations(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {LOCATION_COLS} FROM city_locations "
        "WHERE is_public = TRUE AND concat_ws(' ', name, category, description, address, amenities) ILIKE ALL(%(q)s) "
        "ORDER BY sort_order ASC, name ASC, id ASC LIMIT %(limit)s OFFSET %(offset)s",
        {"q": each_word(search), "limit": limit, "offset": offset},
    ).fetchall()


def all_locations(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {LOCATION_COLS} FROM city_locations ORDER BY sort_order ASC, name ASC").fetchall()


def insert_location(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_locations", values, LOCATION_COLS)


def update_location(conn: Conn, location_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_locations", {**changes, "updated_at": NOW}, {"id": location_id}, LOCATION_COLS)


def delete_location(conn: Conn, location_id: int) -> Row | None:
    return conn.execute("DELETE FROM city_locations WHERE id = %s RETURNING id, name", (location_id,)).fetchone()


# ------------------------------------------------------------------ what other modules use


def official_names(conn: Conn) -> list[str]:
    """Everyone in the directory or on a board, whether or not the public sees them."""
    rows = conn.execute("SELECT name FROM city_directory_entries UNION ALL SELECT member_name FROM city_board_members").fetchall()
    return [r[0] for r in rows]


def published_departments(conn: Conn) -> list[str]:
    """The departments in the public staff directory."""
    if not returned_row(conn.execute("SELECT to_regclass('city_directory_entries')"))[0]:
        return []
    rows = conn.execute(
        "SELECT DISTINCT department FROM city_directory_entries WHERE is_public = TRUE AND TRIM(department) <> ''"
    ).fetchall()
    return [r[0].strip() for r in rows]


CITY_DEPARTMENTS = CityDepartments(published=published_departments)
