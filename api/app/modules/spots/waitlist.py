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
"""The waiting list of a map, such as a dock where every slip is taken.

While anybody waits, nobody can reserve a free spot of that map online. Staff offer it to somebody on the list, for whom
it is then kept until a day, as a spot is for whoever had it last season (see ``renewals.kept_spots``). They reserve it
as any other, and leave the list once it is paid for.
"""
from __future__ import annotations

from datetime import date, datetime, UTC

from psycopg.errors import UniqueViolation

from ...audit import record_audit
from ...db import pool
from ...db.rows import Conn, Row, require_row
from ...messages.mail import send_direct_email
from ...messages.told import who_is_told
from ...people import residency
from ...refusals import Conflict, NotAllowed, NotFound, Refusal
from ...saving.ask_first import ask_first, ask_to_delete
from ...values.civic_time import city_timezone, city_today
from ...values.dates import box_text, date_and_time, long_date, parse_optional_date
from ...values.field_errors import field_error
from . import queries, waitlist_queries
from .links import period_link_name
from .models import OfferIn, WaitlistEntryIn, WaitlistEntryPatch, WaitlistJoinIn
from .periods import get_period, is_on_sale, read_moment
from .renewals import is_kept_from, kept_spots, own_email

_MUST_FIRST = {
    "sign_in": "Sign in to join the waiting list.",
    "confirm_email": "Confirm your email address under My Account first. The offer of a spot is emailed to it.",
    "verify_address": "This waiting list is for residents. Ask the city to verify your address under My Account, or contact city hall.",
    "spots_free": "There are free spots here. Reserve one instead of joining the list.",
    "no": "Contact city hall to join this waiting list.",
}


def _has_free_spot(conn: Conn, map_id: int) -> bool:
    """Whether somebody could reserve a spot of the map online now."""
    now = datetime.now(UTC)
    for period in queries.all_periods(conn):
        if is_on_sale(period, now) and queries.period_covers_map(conn, period["id"], map_id):
            gone = queries.taken_spots(conn, map_id, period["starts_at"], period["ends_at"]) | set(kept_spots(conn, period))
            if any(not s["is_blocked"] and s["id"] not in gone for s in queries.spots_on_map(conn, map_id)):
                return True
    return False


def _may_join(conn: Conn, map_id: int, kind: str, user: dict | None) -> str:
    if kind not in ("residents", "everyone"):
        return "no"
    # A platform support session has no account in the city, and its id may be somebody else's.
    if not user or user.get("is_platform_support"):
        return "sign_in"
    if not own_email(user):
        return "confirm_email"
    if kind == "residents" and not residency.resident_households(conn, user["id"]):
        return "verify_address"
    # The first person to join holds back every free spot from everyone else.
    if not waitlist_queries.count_waiting(conn, map_id) and _has_free_spot(conn, map_id):
        return "spots_free"
    return "yes"


def _map(conn: Conn, map_id: int, *, public: bool) -> Row:
    row = queries.map_row(conn, map_id)
    if not row or (public and not row["is_active"]):
        raise NotFound("Map not found")
    return row


def _offer(row: Row, conn: Conn) -> dict:
    return {
        "offered_spot": row["spot"], "offered_period": row["period"],
        "offered_until": box_text(row["offered_until"], city_timezone(conn)) if row["offered_until"] else "",
    }


_NO_OFFER = {"offered_spot": "", "offered_period": "", "offered_until": ""}


# ------------------------------------------------------------------ for the person who waits


def public_waitlist(map_id: int, user: dict | None) -> dict:
    with pool.connection() as conn:
        kind = _map(conn, map_id, public=True)["waitlist"]
        mine = waitlist_queries.entry_of(conn, map_id, own_email(user)) if kind else None
        return {
            "waitlist": kind,
            "waiting": waitlist_queries.count_waiting(conn, map_id) if kind else 0,
            "may_join": _may_join(conn, map_id, kind, user),
            "mine": {"place": mine["place"], "joined_on": mine["joined_on"].isoformat(), **(_offer(mine, conn) if mine["offer_open"] else _NO_OFFER)}
            if mine else None,
        }


def join(map_id: int, body: WaitlistJoinIn, user: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        may = _may_join(conn, map_id, _map(conn, map_id, public=True)["waitlist"], user)
        if may != "yes":
            raise NotAllowed(_MUST_FIRST[may])
        entry_id = _add(conn, {
            "map_id": map_id, "name": body.name, "email": own_email(user), "phone": body.phone, "note": body.note.strip(), "joined_on": city_today(conn),
        })
        record_audit(user["username"], "spot_waitlist.joined", "spot_waitlist", entry_id, body.name, conn=conn)
    return public_waitlist(map_id, user)


def leave(map_id: int, user: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        mine = waitlist_queries.entry_of(conn, map_id, own_email(user))
        if not mine:
            raise NotFound("You are not on this waiting list")
        ask_first(
            "leave_waitlist", f"Leave the waiting list for {mine['map_name']}?",
            because="You lose your place. If you join again, you start at the end.", button="Leave the list", danger=True,
        )
        waitlist_queries.delete_entry(conn, mine["id"])
        record_audit(user["username"], "spot_waitlist.left", "spot_waitlist", mine["id"], _who(mine), conn=conn)
    return public_waitlist(map_id, user)


# ------------------------------------------------------------------ for staff


def _who(row: Row) -> str:
    return f"{row['name']}, waiting since {long_date(row['joined_on'])}"


def _entry_dict(conn: Conn, row: Row) -> dict:
    return {
        **{key: row[key] for key in ("id", "place", "name", "email", "phone", "note", "staff_note", "offer_open")},
        "joined_on": row["joined_on"].isoformat(), **_offer(row, conn),
    }


def _load(conn: Conn, entry_id: int) -> dict:
    return _entry_dict(conn, require_row(waitlist_queries.entry(conn, entry_id)))


def _find(conn: Conn, entry_id: int) -> Row:
    """The entry, locked."""
    if not waitlist_queries.lock_entry(conn, entry_id):
        raise NotFound("Nobody with that number is waiting")
    return require_row(waitlist_queries.entry(conn, entry_id))


def _add(conn: Conn, values: dict) -> int:
    try:
        with conn.transaction():
            return waitlist_queries.insert_entry(conn, values)
    except UniqueViolation:
        raise field_error("Somebody with this email address is on the list already", "email", status_code=409) from None


def _joined(conn: Conn, raw: str) -> date:
    today = city_today(conn)
    day = parse_optional_date(raw, field="joined_on") or today
    if day > today:
        raise field_error("The day they joined cannot be in the future", "joined_on")
    return day


def list_waiting(map_id: int) -> list[dict]:
    with pool.connection() as conn:
        _map(conn, map_id, public=False)
        return [_entry_dict(conn, row) for row in waitlist_queries.everyone_waiting(conn, map_id)]


def add(map_id: int, body: WaitlistEntryIn, username: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        if not _map(conn, map_id, public=False)["waitlist"]:
            raise Conflict("This map has no waiting list. Turn it on under Maps & Layout first.")
        entry_id = _add(conn, {**body.model_dump(), "email": body.email.lower(), "map_id": map_id, "joined_on": _joined(conn, body.joined_on)})
        record_audit(username, "spot_waitlist.added", "spot_waitlist", entry_id, body.name, conn=conn)
        return _load(conn, entry_id)


def change(entry_id: int, body: WaitlistEntryPatch, username: str) -> dict:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    with pool.connection() as conn, conn.transaction():
        before = _find(conn, entry_id)
        if "joined_on" in changes:
            changes["joined_on"] = _joined(conn, changes["joined_on"])
        if "email" in changes:
            changes["email"] = changes["email"].lower()
            if before["offer_open"] and changes["email"] != before["email"].lower():
                raise Conflict("A spot is kept for this email address. Take back the offer first.")
        try:
            with conn.transaction():
                waitlist_queries.update_entry(conn, entry_id, changes)
        except UniqueViolation:
            raise field_error("Somebody with this email address is on the list already", "email", status_code=409) from None
        result = _load(conn, entry_id)
        record_audit(username, "spot_waitlist.updated", "spot_waitlist", entry_id, result["name"], conn=conn)
        return result


def remove(entry_id: int, username: str) -> None:
    with pool.connection() as conn, conn.transaction():
        row = _find(conn, entry_id)
        ask_to_delete(f"{row['name']} from the waiting list", because=["They lose their place and are not emailed."])
        waitlist_queries.delete_entry(conn, entry_id)
        record_audit(username, "spot_waitlist.removed", "spot_waitlist", entry_id, _who(row), conn=conn)


def _spot_to_offer(conn: Conn, row: Row, body: OfferIn, until: datetime, period: Row) -> str:
    """The label of the spot, when it can be offered to this person."""
    spot = next((s for s in queries.spots_on_map(conn, row["map_id"]) if s["id"] == body.spot_id), None)
    if not spot:
        raise field_error("Choose a spot on the map that they wait for", "spot_id")
    if not queries.period_covers_map(conn, period["id"], row["map_id"]) or not period["is_active"]:
        raise field_error("Choose a season that is turned on and has this map on sale", "period_id")
    if not datetime.now(UTC) < until <= period["ends_at"]:
        raise field_error("The offer must end in the future, and before the season ends", "until")
    waitlist_queries.lock_spot(conn, spot["id"])
    others = waitlist_queries.open_offers(conn, period["id"])
    email = row["email"].lower()
    if spot["is_blocked"] or spot["id"] in queries.taken_spots(conn, row["map_id"], period["starts_at"], period["ends_at"]):
        raise field_error(f"Spot {spot['label']} is not free", "spot_id", status_code=409)
    # The list itself holds back every spot, under no address. Anybody else's is a renewal or an offer.
    kept = {spot_id: whose for spot_id, whose in kept_spots(conn, period, with_list=False).items()} | others
    if is_kept_from(kept, spot["id"], email):
        raise field_error(f"Spot {spot['label']} is kept for somebody else", "spot_id", status_code=409)
    return spot["label"]


def offer(entry_id: int, body: OfferIn, username: str) -> dict:
    """Keep a spot for somebody on the list until a day, and email them."""
    with pool.connection() as conn, conn.transaction():
        row = _find(conn, entry_id)
        period = get_period(conn, body.period_id)
        tz = city_timezone(conn)
        until = read_moment(body.until, tz, "The end of the offer", "until")
        label = _spot_to_offer(conn, row, body, until, period)
        if not row["email"]:
            raise Refusal("An offer is emailed, and this person gave no address. Add it, or record the sale for them under Reservations.")
        last = date_and_time(until.astimezone(tz))
        ask_first(
            "offer_spot", f"Offer {row['map_name']} #{label} to {row['name']} until {last}?",
            because=who_is_told(conn, [row["email"]]), button="Offer the spot",
        )
        waitlist_queries.offer(conn, entry_id, period["id"], body.spot_id, until)
        send_direct_email(
            [row["email"]],
            f"A spot is free for you: {row['map_name']} #{label}",
            f"You are on the waiting list for {row['map_name']}. Spot {label} is kept for you for {period['name']} until {last}.\n\n"
            "To take it, sign in with this email address and reserve it. If you have no account yet, create one with this address. "
            "After that day it may go to the next person. To ask anything, contact City Hall.",
            link_path=f"/reserve/{period_link_name(period['link_name'], period['name'])}",
            conn=conn,
        )
        record_audit(username, "spot_waitlist.offered", "spot_waitlist", entry_id, f"{row['name']}: {row['map_name']} #{label} until {last}", conn=conn)
        return _load(conn, entry_id)


def take_back(entry_id: int, username: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        row = _find(conn, entry_id)
        if not row["offer_open"]:
            raise Conflict("No spot is offered to this person now")
        ask_first(
            "take_back_offer", f"Take back the offer of {row['map_name']} #{row['spot']} to {row['name']}?",
            because="They were emailed that it is kept for them. They are not emailed about this, so tell them.", button="Take back the offer", danger=True,
        )
        waitlist_queries.offer(conn, entry_id, None, None, None)
        record_audit(username, "spot_waitlist.offer_taken_back", "spot_waitlist", entry_id, row["name"], conn=conn)
        return _load(conn, entry_id)
