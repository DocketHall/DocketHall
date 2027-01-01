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

"""How many days the city has to decide on an application, and the last of them.

A permit type says how many days, and how many once an extension notice was sent. A permit can have its own numbers,
which are kept with its planning data. This is the only place that works out the deadline or checks what goes into it.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ....saving.ask_first import ask_first
from ....values.civic_time import city_date_text, city_timezone, city_today
from ....values.dates import add_months, long_date, saved_date
from ....values.field_errors import field_error
from ....db.rows import Conn, Row
from ....text.words import counted
from ..schema import DECIDED_PERMIT_STATUSES, UNDECIDED_PERMIT_STATUSES

MOST_DAYS = 730
# On screen a deadline this close is marked.
_CLOSE = 14

NOT_STARTED = "not_started"


@dataclass(frozen=True)
class DecisionDays:
    """The days allowed, and those allowed once extended. None is no deadline, or no extension."""

    days: int | None = None
    extended: int | None = None


def read_days(raw: Any, field: str, *, least: int = 1) -> int | None:
    """A number of days as typed, or None for an empty box."""
    text = "" if raw is None else str(raw).strip()
    if not text:
        return None
    if isinstance(raw, bool) or not (text.isascii() and text.isdigit()) or not least <= int(text[:6]) <= MOST_DAYS:
        raise field_error(f"Enter a whole number of days from {least} to {MOST_DAYS}", field)
    return int(text)


def require_longer_extension(days: int | None, extended: int | None, field: str = "decision_days_extended") -> None:
    """Both numbers count from the same day, so the extended one is the larger."""
    if extended is None:
        return
    if not days:
        raise field_error("Enter the days to decide first. The extended number counts from the same day.", field)
    if extended <= days:
        raise field_error(f"This is the total with the extension, so it must be more than {counted(days, 'day')}", field)


def days_for(planning: dict, of_type: DecisionDays) -> DecisionDays:
    """What holds for one permit: its own numbers, or else those of its type. Its own 0 is no deadline."""
    own, own_extended = planning.get("decision_days"), planning.get("decision_days_extended")
    days = of_type.days if own in (None, "") else int(own)
    extended = of_type.extended if own_extended in (None, "") else int(own_extended)
    if not days:
        return DecisionDays()
    return DecisionDays(days, extended if extended and extended > days else None)


def _start(planning: dict, submitted: str) -> tuple[date | None, str]:
    """The day the days count from. Until staff say that the application is complete, the day it was sent in."""
    if complete := saved_date(planning.get("complete_date")):
        return complete, "complete"
    return saved_date(submitted), "submitted"


def _urgency(status: str, days_remaining: int) -> str:
    if status in DECIDED_PERMIT_STATUSES:
        return "completed"
    if days_remaining < 0:
        return "overdue"
    return "warning" if days_remaining <= _CLOSE else "ok"


def compute_statutory_clock(planning_data: dict | None, status: str, today: date, of_type: DecisionDays, submitted: str = "") -> dict:
    """Where a permit stands against its deadline. `submitted` is the city's date on which it was sent in, or ""."""
    planning = planning_data if isinstance(planning_data, dict) else {}
    allowed = days_for(planning, of_type)
    start, counted_from = _start(planning, submitted)
    clock = {
        "applies": allowed.days is not None, "type_days": of_type.days, "type_days_extended": of_type.extended,
        "days_allowed": allowed.days, "days_if_extended": allowed.extended,
    }
    if allowed.days is None or start is None:
        return {**clock, "started": False, "statutory_days": allowed.days, "deadline_date": "", "days_remaining": None, "urgency": NOT_STARTED}
    extended = bool(planning.get("extended_60_days")) and allowed.extended is not None
    days = allowed.extended if extended and allowed.extended else allowed.days
    deadline = start + timedelta(days=days)
    days_remaining = (deadline - today).days
    return {
        **clock,
        "started": True,
        "counted_from": counted_from,
        "start_date": start.isoformat(),
        "extended": extended,
        "statutory_days": days,
        "deadline_date": deadline.isoformat(),
        "days_remaining": days_remaining,
        "urgency": _urgency(status, days_remaining),
    }


def type_days(row: Row | dict | None) -> DecisionDays:
    """The numbers of a permit type, from any row or dict that has its two columns."""
    return DecisionDays(row["decision_days"], row["decision_days_extended"]) if row else DecisionDays()


def decide_by(row: Row, of_type: DecisionDays, today: date, zone: ZoneInfo) -> date | None:
    """The last day to decide on an application that still waits, or None. `row` has the permit's `submitted_at`."""
    submitted = city_date_text(row["submitted_at"].isoformat() if row["submitted_at"] else "", zone)
    clock = compute_statutory_clock(row["planning_data"], row["status"], today, of_type, submitted)
    return saved_date(clock["deadline_date"]) if row["status"] in UNDECIDED_PERMIT_STATUSES else None


# The days a permit has, written as SQL, for the queue's export. `days_for` is the rule.
HAS_DEADLINE_SQL = (
    "COALESCE(NULLIF(planning_data->>'decision_days', '')::int, "
    "(SELECT t.decision_days FROM permit_types t WHERE t.id = permits.permit_type_id), 0) > 0"
)


def ask_before_moving_deadlines(conn: Conn, type_id: int, name: str, before: DecisionDays, after: DecisionDays) -> None:
    """A type's numbers count for its open permits too, except those with their own."""
    if before == after:
        return
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM permits WHERE permit_type_id = %s AND status = ANY(%s) "
        "AND COALESCE(planning_data->>'decision_days', '') = ''",
        (type_id, list(UNDECIDED_PERMIT_STATUSES)),
    ).fetchone()
    if not row or not row["n"]:
        return
    ask_first(
        "permits.move_deadlines", f"Change the decision deadline of {name}?",
        because=[
            f"{counted(row['n'], 'application')} of this type {'waits' if row['n'] == 1 else 'wait'} for a decision, and "
            f"{'its deadline changes' if row['n'] == 1 else 'their deadlines change'} too.",
            "A permit with its own number of days keeps it.",
        ],
        button="Change Deadline",
    )


# ------------------------------------------------------------------ what staff type on one permit

_HEARING_DATES = (
    ("public_hearing_date", "Public Hearing Date"),
    ("planning_commission_date", "Planning Commission Date"),
    ("council_hearing_date", "City Council Action Date"),
)


@dataclass(frozen=True)
class _Planning:
    """The planning data of one permit before and after a save. Only what changes is checked, so that a permit from
    before a rule can still be corrected."""

    old: dict
    new: dict
    of_type: DecisionDays
    submitted: str
    today: date

    def changed(self, *keys: str) -> bool:
        return any((self.new.get(k) or "") != (self.old.get(k) or "") for k in keys)

    def typed_day(self, key: str) -> date | None:
        """The day in this box when this save put it there."""
        return saved_date(self.new.get(key)) if self.changed(key) else None

    @property
    def allowed(self) -> DecisionDays:
        return days_for(self.new, self.of_type)

    @property
    def start(self) -> date | None:
        return _start(self.new, self.submitted)[0]


def _check_days(p: _Planning) -> None:
    if not p.changed("decision_days", "decision_days_extended"):
        return
    own_extended = p.new.get("decision_days_extended")
    days = p.of_type.days if p.new.get("decision_days") in (None, "") else p.new["decision_days"]
    require_longer_extension(days, own_extended if isinstance(own_extended, int) else None)
    if p.new.get("extended_60_days") and p.allowed.days is not None and p.allowed.extended is None:
        raise field_error(
            f"This permit is extended, so its total days must be more than {counted(p.allowed.days, 'day')}. "
            "Enter them, or clear the extension.",
            "decision_days_extended",
        )


def _check_past_days(p: _Planning) -> None:
    """These say what has happened, so they cannot be a day to come."""
    for key, what in (
        ("complete_date", "The application is complete only once that day has come"),
        ("neighbor_notice_sent_date", "The notice is sent only once that day has come"),
    ):
        day = p.typed_day(key)
        if day and day > p.today:
            raise field_error(f"{what}. Choose today or an earlier date.", key)


def _check_hearing_days(p: _Planning) -> None:
    for key, label in _HEARING_DATES:
        day = p.typed_day(key)
        if day and day < p.today:
            raise field_error(f"{label} has passed. Choose today or a later date.", key)


def _check_extension(p: _Planning) -> None:
    """An extension counts only with the day its notice was sent, and only a notice sent in time extends anything."""
    if not p.new.get("extended_60_days") or not p.changed("extended_60_days", "extension_notice_date"):
        return
    allowed, start, sent = p.allowed, p.start, saved_date(p.new.get("extension_notice_date"))
    if allowed.days is None or allowed.extended is None:
        raise field_error("This permit has no extended number of days. Enter it first, or clear this box.", "extended_60_days")
    if sent is None:
        raise field_error("Enter the day the extension notice was sent", "extension_notice_date")
    if sent > p.today:
        raise field_error("The notice is sent only once that day has come. Choose today or an earlier date.", "extension_notice_date")
    if start and sent < start:
        raise field_error(f"The days count from {long_date(start)}, so the notice cannot be from before that.", "extension_notice_date")
    if start and sent > (last := start + timedelta(days=allowed.days)):
        raise field_error(
            f"The deadline was {long_date(last)}, and a notice sent after it extends nothing. "
            "If the applicant agreed to more time, enter this permit's own number of days instead.",
            "extension_notice_date",
        )


def _unlikely_planning_days(p: _Planning) -> list[str]:
    """Days that may be meant, but are more often a slip."""
    doubts = []
    complete, submitted = p.typed_day("complete_date"), saved_date(p.submitted)
    if complete and submitted and complete < submitted:
        doubts.append(f"The application was sent in on {long_date(submitted)}, after the complete date, {long_date(complete)}.")
    clock = compute_statutory_clock(p.new, "submitted", p.today, p.of_type, p.submitted)
    deadline = saved_date(clock["deadline_date"])
    for key, label in _HEARING_DATES:
        day = p.typed_day(key)
        if not day:
            continue
        if day > add_months(p.today, 24):
            doubts.append(f"{label}, {long_date(day)}, is more than two years away.")
        elif deadline and day > deadline:
            doubts.append(f"{label}, {long_date(day)}, is after the deadline to decide, {long_date(deadline)}.")
    return doubts


def _unlikely_permit_days(expires: date | None, final: date | None, today: date) -> list[str]:
    doubts = []
    if expires and expires < today:
        doubts.append(f"The expiration date, {long_date(expires)}, has passed.")
    if expires and expires > add_months(today, 120):
        doubts.append(f"The expiration date, {long_date(expires)}, is more than 10 years away.")
    if final and not add_months(today, -120) <= final <= add_months(today, 24):
        doubts.append(f"The assessment final date, {long_date(final)}, is not close to today.")
    return doubts


def check_dates(
    conn: Conn, permit: dict, planning: dict | None, old_planning: dict, *, expires: date | None = None, final: date | None = None,
) -> None:
    """Refuse days that cannot be right, and ask about those that are unlikely.

    `planning` is the cleaned planning data after this save, or None when it is not part of it. `expires` and `final`
    are given only when this save changes them.
    """
    today = city_today(conn)
    doubts = _unlikely_permit_days(expires, final, today)
    if planning is not None:
        p = _Planning(old_planning, planning, permit_type_days(conn, permit["permit_type_id"]), submitted_day(conn, permit), today)
        for check in (_check_days, _check_past_days, _check_hearing_days, _check_extension):
            check(p)
        doubts += _unlikely_planning_days(p)
    if doubts:
        ask_first(
            "permits.unlikely_dates", f"Use these dates on permit {permit['permit_number']}?", because=doubts, button="Use These Dates",
        )


def permit_type_days(conn: Conn, type_id: int | None) -> DecisionDays:
    return type_days(conn.execute("SELECT decision_days, decision_days_extended FROM permit_types WHERE id = %s", (type_id,)).fetchone())


def submitted_day(conn: Conn, permit: dict) -> str:
    return city_date_text(permit["submitted_at"], city_timezone(conn))
