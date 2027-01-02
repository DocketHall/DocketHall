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

"""Lists of agendas for staff, the council and the public, and what earlier meetings say about people and ordinances."""
from __future__ import annotations

from collections.abc import Iterator

from ...values.civic_time import city_today
from ...db import pool
from ...registry.offers import BodySeats
from ...registry import find_offer
from ...db.rows import Conn, Row
from . import member_names, motion_queries, queries
from .helpers import load_preferences
from .publishing import posting_deadline


def _listed(r: Row) -> dict:
    return {
        "id": r["id"],
        "title": r["title"],
        "body": r["body"],
        "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else None,
        "meeting_time": r["meeting_time"],
        "status": r["status"],
        "finalized_at": r["finalized_at"].isoformat() if r["finalized_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "media_url": r["media_url"],
        "media_type": r["media_type"],
        "minutes_status": r["minutes_status"],
        "amended_at": r["amended_at"].isoformat() if r["amended_at"] else None,
        "cancelled_at": r["cancelled_at"].isoformat() if r["cancelled_at"] else None,
        "item_count": r["item_count"],
        "doc_count": r["doc_count"],
    }


def staff_list(status: str | None, limit: int, offset: int, *, boards: list[str] | None = None) -> list[dict]:
    """With when to post each agenda that is still to be published, for a meeting still to come. Without boards, of all."""
    with pool.connection() as conn:
        settings, today = load_preferences(conn), city_today(conn)

        def post_by(r: Row) -> str | None:
            if r["finalized_at"] or not r["meeting_date"] or r["meeting_date"] < today:
                return None
            deadline = posting_deadline(conn, settings, r["meeting_date"], r["meeting_time"])
            return deadline.isoformat() if deadline else None

        return [{**_listed(r), "post_by": post_by(r)} for r in queries.staff_agenda_list(conn, status, limit, offset, boards)]


def finalized_list(limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = queries.finalized_agenda_list(conn, limit, offset)
        today = city_today(conn)
    return [
        {
            **_listed(r),
            "has_transcript": bool(r["has_transcript"]),
            "has_captions": bool(r["has_captions"]),
            "has_uploaded_packet": bool(r["has_uploaded_packet"]),
            "pdf_sizes": r["pdf_sizes"],
            "upcoming": bool(r["meeting_date"]) and r["meeting_date"] >= today,
        }
        for r in rows
    ]


def _voters(roll_calls: list) -> Iterator[str]:
    for roll_call in roll_calls:
        if isinstance(roll_call, list):
            for entry in roll_call:
                yield str(entry.get("member") or "")


def _seated(conn: Conn, body: str) -> list[str]:
    seats = find_offer(BodySeats)
    return seats.members(conn, body.strip()) if seats and body.strip() else []


def seat_count(conn: Conn, body: str) -> int:
    """How many people the city has listed on this council or board, or 0 when it has listed none."""
    return len(_seated(conn, body))


def body_seats(body: str) -> list[str]:
    """The people the city has listed on this council or board."""
    with pool.connection() as conn:
        return _seated(conn, body)


def council_roster() -> list[str]:
    """Council members, then people named in recent roll calls. Capital letters do not make another person.

    What is chosen here is published with the vote, so a member is listed by the name on the account if it has one.
    """
    with pool.connection() as conn:
        recorded = [*queries.council_usernames(conn), *_voters(queries.recent_roll_calls(conn))]
        names = {who.lower(): name for who, name in member_names.names_by_sign_in(conn).items() if name}
    roster: dict[str, str] = {}
    for name in (names.get(who.lower(), who) for who in map(str.strip, recorded)):
        if name:
            roster.setdefault(name.lower(), name)
    return list(roster.values())


def ordinance_history(limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = queries.ordinance_items(conn, limit, offset)
        motions = motion_queries.motions_of(conn, [r["item_id"] for r in rows])
    return [
        {
            "item_id": r["item_id"],
            "ordinance_number": r["ordinance_number"] or "",
            "title": r["title"],
            "minutes_action": r["minutes_action"] or "",
            "minutes_motion_by": r["minutes_motion_by"] or "",
            "minutes_second_by": r["minutes_second_by"] or "",
            "minutes_vote": r["minutes_vote"] or "",
            "minutes_roll_call": r["minutes_roll_call"] if isinstance(r["minutes_roll_call"], list) else [],
            "motions": motions.get(r["item_id"], []),
            "agenda_id": r["agenda_id"],
            "agenda_title": r["agenda_title"],
            "body": r["body"] or "",
            "meeting_date": r["meeting_date"].isoformat() if r["meeting_date"] else "",
        }
        for r in rows
    ]
