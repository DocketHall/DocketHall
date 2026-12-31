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

"""The programs on offer: listing, adding, changing and deleting them."""
from __future__ import annotations

from datetime import date


from ...refusals import Conflict, NotFound, Refusal
from ...values.dates import parse_optional_date, require_order
from ...messages.told import who_is_told
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...values.civic_time import city_today
from ...db import pool
from ...db.rows import Conn, Row
from . import program_queries as queries
from .booking_fees import PROGRAM_PRICES, fee_text, program_price, require_prices, require_program_price
from .links import program_path
from .program_mail import Promotion, email_cancellations, email_promotions, email_reopening
from .program_models import ProgramIn, ProgramPatch
from .program_places import HOLD_DAYS, is_current, promote_waitlist, reopen, sweep_expired_holds

_TEXTS = {"category", "description", "instructor", "location", "age_group", "schedule_summary", "fee_amount", "fee_note"}
_SETTINGS = {"capacity", "is_public", "status"}


def _program_dict(r: Row) -> dict:
    capacity, enrolled, waitlist = r["capacity"], r["enrolled_count"], r["waitlist_count"]
    # Open spots belong to the waitlist first, so a program with a waitlist is full to newcomers.
    is_full = capacity > 0 and (enrolled >= capacity or waitlist > 0)
    spots_remaining = (0 if is_full else capacity - enrolled) if capacity > 0 else None
    price = program_price(r)
    return {
        "id": r["id"],
        "title": r["title"],
        "category": r["category"],
        "description": r["description"],
        "instructor": r["instructor"],
        "location": r["location"],
        "age_group": r["age_group"],
        "schedule_summary": r["schedule_summary"],
        "start_date": r["start_date"].isoformat(),
        "end_date": r["end_date"].isoformat() if r["end_date"] else "",
        "registration_deadline": r["registration_deadline"].isoformat() if r["registration_deadline"] else "",
        "capacity": capacity,
        "fee_amount": r["fee_amount"],
        "fee_note": r["fee_note"],
        "fee_text": fee_text(price.fee_cents),
        "fee_how": price.how,
        "is_public": r["is_public"],
        "status": r["status"],
        "created_at": r["created_at"].isoformat(),
        "updated_at": r["updated_at"].isoformat(),
        "enrolled_count": enrolled,
        "waitlist_count": waitlist,
        "spots_remaining": spots_remaining,
        "is_full": is_full,
    }


def _has_ended(program: dict, today: str) -> bool:
    return bool(program["end_date"]) and program["end_date"] < today


def public_programs(category: str) -> list[dict]:
    """What residents see. One that has ended, or takes no more registrations by date, shows as closed, and ended ones last."""
    sweep_expired_holds()
    with pool.connection() as conn:
        today = city_today(conn).isoformat()
        programs = [_program_dict(r) for r in queries.public_programs(conn, category.strip())]
    for p in programs:
        if p["status"] == "open" and (_has_ended(p, today) or "" < p["registration_deadline"] < today):
            p["status"] = "closed"
    return sorted(programs, key=lambda p: _has_ended(p, today))


def list_programs(limit: int, offset: int) -> list[dict]:
    sweep_expired_holds()
    with pool.connection() as conn:
        return [_program_dict(r) for r in queries.all_programs(conn, limit, offset)]


def _check_dates(start: date, end: date | None, deadline: date | None) -> None:
    require_order(start, end, "The end date is before the start date", "end_date")
    require_order(deadline, start, "The registration deadline is after the program starts", "registration_deadline")


def create_program(body: ProgramIn, actor: str) -> dict:
    start = parse_optional_date(body.start_date, field="start_date")
    if not start:
        raise Refusal("Start date is required")
    texts = {name: text.strip() for name, text in body.model_dump(include=_TEXTS | {"title"}).items()}
    values = {
        **texts,
        **body.model_dump(include=_SETTINGS),
        "category": texts["category"] or "Recreation",
        "start_date": start,
        "end_date": parse_optional_date(body.end_date, field="end_date"),
        "registration_deadline": parse_optional_date(body.registration_deadline, field="registration_deadline"),
    }
    _check_dates(start, values["end_date"], values["registration_deadline"])
    values |= require_prices(texts, PROGRAM_PRICES)
    require_program_price(values)
    with pool.connection() as conn:
        result = _program_dict(queries.program_with_counts(conn, queries.insert_program(conn, values)))
        record_audit(actor, "calendar.program_create", "recreation_programs", result["id"], f"Created program {result['title']}", conn=conn)
        return result


def _read_changes(body: ProgramPatch) -> dict:
    """The columns to change. A text, setting or start date left out or empty stays as it is; the other dates can be cleared."""
    changes = body.model_dump(include=_SETTINGS, exclude_none=True)
    changes |= {name: text.strip() for name, text in body.model_dump(include=_TEXTS, exclude_none=True).items()}
    if body.title is not None:
        changes["title"] = body.title
    if start := parse_optional_date(body.start_date, field="start_date"):
        changes["start_date"] = start
    for name in ("end_date", "registration_deadline"):
        if name in body.model_fields_set:
            changes[name] = parse_optional_date(getattr(body, name), field=name)
    return changes | require_prices(changes, PROGRAM_PRICES)


def _ask_to_cancel(conn: Conn, program: Row, registrants: list[Row]) -> None:
    paid = any(r["payment_status"] == "paid" for r in registrants)
    ask_first(
        "cancel", f"Cancel the program “{program['title']}”?", button="Cancel Program", danger=True,
        because=[
            f"Registrations on its roster: {len(registrants)}.",
            who_is_told(conn, [r["contact_email"] for r in registrants], "that it is cancelled"),
            "Paid fees are not refunded by this." if paid else "",
        ],
    )


def _reopen(conn: Conn, program: Row) -> list[Promotion]:
    """Tell those who were told of the cancellation that the program runs after all. Returns who got a place by it."""
    promoted, others = reopen(conn, program)
    emails = [*(p.email for p in promoted), *(r["contact_email"] for r in others)]
    if emails:
        ask_first(
            "reopen", f"Reopen the program “{program['title']}”?", button="Reopen Program",
            because=[f"Registrations on its roster: {len(emails)}.", who_is_told(conn, emails, "that it takes place after all")],
        )
    email_reopening(conn, others, program, hold_days=HOLD_DAYS)
    return promoted


def update_program(program_id: int, body: ProgramPatch, actor: str) -> dict:
    """Save the changes. New places go to the waitlist, whose registration numbers are added to the answer."""
    changes = _read_changes(body)
    promoted: list[Promotion] = []
    with pool.connection() as conn, conn.transaction():
        stored = queries.lock_program(conn, program_id)
        # Dates saved before they were checked must not stop other changes.
        dates = ("start_date", "end_date", "registration_deadline")
        if stored and any(name in changes and changes[name] != stored[name] for name in dates):
            _check_dates(*(changes.get(name, stored[name]) for name in dates))
        if stored:
            require_program_price({**stored, **changes})
        registrants: list[Row] = []
        if stored and body.status == "cancelled" and is_current(conn, stored):
            registrants = queries.active_registrants(conn, program_id)
            if registrants:
                _ask_to_cancel(conn, stored, registrants)
        program = queries.update_program(conn, program_id, changes)
        if not program:
            raise NotFound("Program not found")
        if stored and stored["status"] == "cancelled" and is_current(conn, program):
            promoted = _reopen(conn, program)
        elif body.capacity is not None and program["status"] != "cancelled":
            promoted = promote_waitlist(conn, program)
        result = _program_dict(queries.program_with_counts(conn, program_id))
        email_promotions(conn, promoted, program)
        email_cancellations(conn, registrants, program, page=program_path(program_id, ""))
        confirmed = f"; confirmed {len(promoted)} from the waitlist" if promoted else ""
        record_audit(actor, "calendar.program_update", "recreation_programs", program_id, f"Updated program #{program_id}{confirmed}", conn=conn)
    if promoted:
        result["promoted_registration_numbers"] = [p.number for p in promoted]
    return result


def delete_program(program_id: int, actor: str) -> str:
    """Delete a program that nobody has paid for, and tell those who counted on it. Returns its title."""
    with pool.connection() as conn, conn.transaction():
        program = queries.lock_program(conn, program_id)
        if not program:
            raise NotFound("Program not found")
        if queries.has_paid_registration(conn, program_id):
            raise Conflict("Cannot delete a program with paid registrations; cancel or close it instead")
        registrants = queries.active_registrants(conn, program_id) if is_current(conn, program) else []
        count = queries.count_all_registrations(conn, program_id)
        ask_to_delete(f"the program “{program['title']}”", because=[
            f"Its registrations are deleted with it: {count}." if count else "",
            who_is_told(conn, [r["contact_email"] for r in registrants], "that it is cancelled"),
        ])
        email_cancellations(conn, registrants, program, page="/reserve")
        queries.delete_program(conn, program_id)
        record_audit(actor, "calendar.program_delete", "recreation_programs", program_id, f"Deleted program {program['title']}", conn=conn)
    return program["title"]
