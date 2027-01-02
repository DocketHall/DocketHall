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
"""Renewing a spot: whoever had it last season can have it again before anyone else."""
from __future__ import annotations

from datetime import datetime, UTC

from ...audit import record_audit
from ...db import pool
from ...db.rows import Conn, Row
from ...messages.mail import send_direct_email
from ...messages.told import who_is_told
from ...refusals import Conflict
from ...saving.ask_first import ask_first
from ...text.words import counted
from ...values.civic_time import city_timezone
from ...values.dates import date_and_time
from . import queries, waitlist_queries
from .links import period_link_name
from .periods import are_renewals_open, get_period


def own_email(user: dict | None) -> str:
    """The address that the person signed in has proven to be theirs, or ""."""
    return ((user or {}).get("email") or "").strip().lower() if user and user.get("email_verified") else ""


def kept_spots(conn: Conn, period: Row, *, with_list: bool = True) -> dict[int, str]:
    """The spots that only one person can reserve now, each with their address in lower case, or "" when nobody can.

    Last season's holder comes before the waiting list. ``with_list`` also holds back the free spots that the list waits for.
    """
    kept = dict.fromkeys(waitlist_queries.spots_for_the_list(conn, period["id"]), "") if with_list else {}
    if are_renewals_open(period, datetime.now(UTC)):
        kept |= {r["spot_id"]: r["buyer_email"].strip().lower() for r in queries.renewable_spots(conn, period)}
    return kept | waitlist_queries.open_offers(conn, period["id"])


def is_kept_from(kept: dict[int, str], spot_id: int, email: str) -> bool:
    """Whether the spot is kept for somebody other than the owner of this address."""
    return spot_id in kept and not (email and kept[spot_id] == email)


def refuse_kept(conn: Conn, period: Row, spot_ids: list[int], user: dict | None) -> None:
    kept, email = kept_spots(conn, period), own_email(user)
    if any(is_kept_from(kept, spot_id, email) for spot_id in spot_ids):
        raise Conflict(
            "One of those spots is kept for whoever had it last season, or for the waiting list. If it is kept for you, "
            "sign in with the email address that the city has for you, or contact city hall.",
        )


def list_renewals(period_id: int) -> list[dict]:
    """Empty for a period without renewals. They stay listed after the last day, so that staff see who did not renew."""
    with pool.connection() as conn:
        rows = queries.renewable_spots(conn, get_period(conn, period_id))
    return [
        {
            "spot_id": r["spot_id"], "spot_label": r["label"], "map_name": r["map_name"], "buyer_name": r["buyer_name"],
            "buyer_email": r["buyer_email"], "buyer_phone": r["buyer_phone"], "seasons": r["seasons"], "reserved": r["reserved"],
        }
        for r in rows
    ]


def remind(period_id: int, username: str) -> int:
    """Email everyone who has not reserved their spot again. Returns how many people that was."""
    with pool.connection() as conn, conn.transaction():
        period = get_period(conn, period_id)
        now = datetime.now(UTC)
        if not period["is_active"] or not period["renewals_until"] or now >= period["renewals_until"]:
            raise Conflict("Spots can be renewed only while the season is turned on and the last day to renew has not passed")
        spots: dict[str, list[str]] = {}
        for r in queries.renewable_spots(conn, period):
            if not r["reserved"] and r["buyer_email"]:
                spots.setdefault(r["buyer_email"].strip().lower(), []).append(f"{r['map_name']} #{r['label']}")
        if not spots:
            raise Conflict("Everyone with an email address has reserved their spot already")
        people = list(spots)
        ask_first(
            "remind_renewals", f"Email {counted(len(people), 'person', 'people')} about renewing for {period['name']}?",
            because=who_is_told(conn, people), button="Send emails",
        )
        tz = city_timezone(conn)
        until = date_and_time(period["renewals_until"].astimezone(tz))
        opens = "" if period["sales_open_at"] <= now else f" You can reserve from {date_and_time(period['sales_open_at'].astimezone(tz))}."
        for email, theirs in spots.items():
            send_direct_email(
                [email],
                f"Keep your spot for {period['name']}",
                f"You had {', '.join(theirs)} last season. It is kept for you until {until}.{opens}\n\n"
                "To have it again, sign in with this email address and reserve it. After that day it goes on sale to others.",
                link_path=f"/reserve/{period_link_name(period['link_name'], period['name'])}",
                conn=conn,
            )
        record_audit(username, "spot_period.renewals_reminded", "spot_periods", period_id, f"{period['name']}: {counted(len(people), 'person', 'people')}", conn=conn)
        return len(people)
