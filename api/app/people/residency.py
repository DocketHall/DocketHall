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
"""Which people the city has checked live at, or own, an address, and what the city counts as a resident.

Someone asks about one of their saved addresses, with proof. Staff decide. An approval is for that person at that
address, until it expires or the address is changed. The proof itself is deleted once staff decide.

Other features ask ``resident_households``. The routes are in ``residency_routes.py``.
"""
from __future__ import annotations

from datetime import date
import re

from ..values.civic_time import city_today
from ..db.rows import Conn, Row
from ..text.search_words import each_word
from ..saving.writes import NOW, insert_row, update_row, upsert_row

PROOF_KINDS = {
    "utility_bill": "Utility bill",
    "lease": "Lease",
    "tax_statement": "Property tax statement",
    "photo_id": "Driver's license or state ID",
    "other": "Something else",
}

_DEFAULTS = {"enabled": False, "connections": ["owner", "renter"], "must_live_there": True, "owner_years": 3, "renter_years": 1}

# Words people write in several ways, so that one home is not counted as two.
_SAME_WORD = {
    "street": "st", "avenue": "ave", "av": "ave", "road": "rd", "drive": "dr", "lane": "ln", "court": "ct",
    "boulevard": "blvd", "circle": "cir", "place": "pl", "trail": "trl", "parkway": "pkwy", "highway": "hwy",
    "terrace": "ter", "square": "sq", "north": "n", "south": "s", "east": "e", "west": "w", "northeast": "ne",
    "northwest": "nw", "southeast": "se", "southwest": "sw",
}
_UNIT_WORDS = {"apt", "apartment", "unit", "ste", "suite"}


def address_words(text: str) -> list[str]:
    """An address as the words that tell it from another: "12 Oak Street, Apt. 2" is 12, oak, st, 2."""
    words = re.findall(r"[^\W_]+", re.sub(r"['’]", "", text.lower()))
    return [_SAME_WORD.get(word, word) for word in words if word not in _UNIT_WORDS]


def household_key(address: Row | dict) -> str:
    """The same for everyone at one address, however they wrote it."""
    return " ".join([*address_words(f"{address['line1']} {address['line2']}"), address["zip_code"][:5]])


def address_line(address: Row | dict) -> str:
    place = f"{address['city']}, {address['state']} {address['zip_code']}"
    return ", ".join(part for part in (address["line1"], address["line2"], place) if part)


def load_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT enabled, connections, must_live_there, owner_years, renter_years FROM residency_settings WHERE id = 1"
    ).fetchone()
    return {key: row[key] for key in _DEFAULTS} if row else dict(_DEFAULTS)


def save_settings(conn: Conn, values: dict) -> None:
    upsert_row(conn, "residency_settings", "id", {"id": 1, **values, "updated_at": NOW})


def last_day(conn: Conn, connection: str) -> date:
    """The last day an approval given today counts."""
    rules = load_settings(conn)
    years = rules["owner_years"] if connection == "owner" else rules["renter_years"]
    today = city_today(conn)
    try:
        return today.replace(year=today.year + years)
    except ValueError:  # 29 February
        return today.replace(year=today.year + years, day=28)


def resident_households(conn: Conn, user_id: int) -> list[str]:
    """The household of each address where the city counts this person as a resident today. Empty for anyone else."""
    rules = load_settings(conn)
    rows = conn.execute(
        "SELECT DISTINCT household_key FROM address_verifications "
        "WHERE user_id = %s AND address_id IS NOT NULL AND status = 'approved' AND expires_on >= %s "
        "AND connection = ANY(%s) AND (lives_there OR NOT %s) ORDER BY household_key",
        (user_id, city_today(conn), rules["connections"], rules["must_live_there"]),
    ).fetchall()
    return [row["household_key"] for row in rows]


def _standing(rows: list[Row], households: set[str], today: date) -> dict:
    """Where one address stands, from its requests, newest first."""
    decided = [row for row in rows if row["status"] in ("approved", "declined", "ended")]
    approved = next((row for row in decided if row["status"] == "approved"), None)
    state = "none"
    if approved and approved["expires_on"] >= today:
        state = "verified"
    elif decided:
        state = "expired" if decided[0]["status"] == "approved" else decided[0]["status"]
    return {
        "state": state,
        "waiting": any(row["status"] == "waiting" for row in rows),
        "until": approved["expires_on"].isoformat() if state in ("verified", "expired") and approved else "",
        "reason": decided[0]["reason"] if decided else "",
        "is_resident": state == "verified" and approved is not None and approved["household_key"] in households,
    }


def standings(conn: Conn, user_id: int) -> dict[int, dict]:
    """For the person themselves: where each address that they asked about stands."""
    by_address: dict[int, list[Row]] = {}
    for row in conn.execute(
        "SELECT address_id, status, reason, expires_on, household_key FROM address_verifications "
        "WHERE user_id = %s AND address_id IS NOT NULL AND status <> 'cancelled' ORDER BY id DESC",
        (user_id,),
    ).fetchall():
        by_address.setdefault(row["address_id"], []).append(row)
    if not by_address:
        return {}
    households = set(resident_households(conn, user_id))
    today = city_today(conn)
    return {address_id: _standing(rows, households, today) for address_id, rows in by_address.items()}


def ask(conn: Conn, user_id: int, address: Row, values: dict) -> int:
    return insert_row(conn, "address_verifications", {
        "user_id": user_id, "address_id": address["id"], "address_text": address_line(address),
        "household_key": household_key(address), "connection": address["connection"], **values,
    })["id"]


def is_waiting(conn: Conn, address_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM address_verifications WHERE address_id = %s AND status = 'waiting'", (address_id,)
    ).fetchone() is not None


def _take_proofs(conn: Conn, where: str, params: tuple) -> list[str]:
    """Forget the proof files of these requests. Returns their storage keys, to delete once the change is saved."""
    rows = conn.execute(
        f"SELECT id, proof_file_key FROM address_verifications WHERE proof_file_key <> '' AND {where} FOR UPDATE", params
    ).fetchall()
    conn.execute(
        "UPDATE address_verifications SET proof_file_key = '', proof_file_name = '' WHERE id = ANY(%s)",
        ([row["id"] for row in rows],),
    )
    return [row["proof_file_key"] for row in rows]


def withdraw(conn: Conn, user_id: int, address_id: int) -> tuple[bool, list[str]]:
    """Take back a request that nobody has decided. Returns whether there was one, and the files to delete."""
    files = _take_proofs(conn, "user_id = %s AND address_id = %s AND status = 'waiting'", (user_id, address_id))
    found = conn.execute(
        "UPDATE address_verifications SET status = 'cancelled' "
        "WHERE user_id = %s AND address_id = %s AND status = 'waiting' RETURNING id",
        (user_id, address_id),
    ).fetchone()
    return found is not None, files


def forget_address(conn: Conn, address_id: int) -> list[str]:
    """Call before an address is changed or deleted: nothing decided about it is true of the new one.

    What was decided, by whom and when is kept. Returns the files to delete.
    """
    files = _take_proofs(conn, "address_id = %s", (address_id,))
    conn.execute(
        "UPDATE address_verifications SET address_id = NULL, "
        "status = CASE WHEN status IN ('waiting', 'approved') THEN 'cancelled' ELSE status END WHERE address_id = %s",
        (address_id,),
    )
    return files


def proof_files_of(conn: Conn, user_id: int) -> list[str]:
    """Call before an account is deleted. Returns the files to delete."""
    return _take_proofs(conn, "user_id = %s", (user_id,))


# ------------------------------------------------------------------ for staff

_FOR_STAFF = (
    "v.id, v.user_id, v.address_id, v.address_text, v.household_key, v.connection, v.lives_there, v.status, v.proof_kind, "
    "v.proof_file_key, v.proof_file_name, v.requested_at, v.decided_by, v.decided_at, v.expires_on, "
    "u.username, u.first_name, u.last_name, u.email, u.phone"
)


def requests_waiting(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {_FOR_STAFF} FROM address_verifications v JOIN users u ON u.id = v.user_id "
        "WHERE v.status = 'waiting' ORDER BY v.requested_at, v.id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def verified_people(conn: Conn, search: str, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {_FOR_STAFF} FROM address_verifications v JOIN users u ON u.id = v.user_id "
        "WHERE v.status = 'approved' AND v.expires_on >= %s "
        "AND concat_ws(' ', u.first_name, u.last_name, u.username, u.email, v.address_text) ILIKE ALL(%s) "
        "ORDER BY v.address_text, v.id LIMIT %s OFFSET %s",
        (city_today(conn), each_word(search), limit, offset),
    ).fetchall()


def verified_at(conn: Conn, household_keys: list[str]) -> list[Row]:
    """Who else is verified at these addresses."""
    return conn.execute(
        "SELECT household_key, user_id FROM address_verifications "
        "WHERE household_key = ANY(%s) AND status = 'approved' AND expires_on >= %s",
        (household_keys, city_today(conn)),
    ).fetchall()


def request_row(conn: Conn, request_id: int, *, lock: bool = False) -> Row | None:
    return conn.execute(
        f"SELECT {_FOR_STAFF} FROM address_verifications v JOIN users u ON u.id = v.user_id WHERE v.id = %s"
        + (" FOR UPDATE OF u, v" if lock else ""),
        (request_id,),
    ).fetchone()


def decide(conn: Conn, row: Row, status: str, *, decided_by: str, **values) -> list[str]:
    """Record what staff decided. Returns the proof files to delete."""
    files = _take_proofs(conn, "id = %s", (row["id"],))
    if status == "approved":  # it replaces the one that was about to expire
        conn.execute(
            "UPDATE address_verifications SET status = 'cancelled' WHERE address_id = %s AND status = 'approved'",
            (row["address_id"],),
        )
    update_row(
        conn, "address_verifications", {"status": status, "decided_by": decided_by, "decided_at": NOW, **values},
        {"id": row["id"]},
    )
    return files
