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

"""Which to-dos are due for a meeting."""
from dataclasses import dataclass
from datetime import date

from ...values.dates import add_months
from ...db.rows import Conn


@dataclass(frozen=True)
class Meeting:
    body: str
    date: date  # today, when the meeting has no date yet
    has_date: bool
    first_in_month: bool


def is_first_in_month(conn: Conn, agenda_id: int, body: str, meeting_date: date | None) -> bool:
    """Whether no agenda of the same body meets earlier that month. An agenda without a date is never first."""
    if not meeting_date:
        return False
    month_start = date(meeting_date.year, meeting_date.month, 1)
    month_end = add_months(month_start, 1)
    earlier = conn.execute(
        "SELECT 1 FROM agendas "
        "WHERE body = %s AND meeting_date >= %s AND meeting_date < %s "
        "  AND (meeting_date < %s OR (meeting_date = %s AND id < %s)) "
        "LIMIT 1",
        (body, month_start, month_end, meeting_date, meeting_date, agenda_id),
    ).fetchone()
    return earlier is None


def is_due(item: dict, meeting: Meeting) -> bool:
    """Whether an open to-do belongs on this meeting's agenda."""
    if item["todo_status"] == "done":
        return False
    if item["target_body"] and item["target_body"] != meeting.body:
        return False

    rec = item["recurrence"]
    if rec == "every_agenda":
        return True
    if rec == "first_agenda_month":
        month = item["recurrence_month"]
        return bool(month and meeting.has_date and meeting.date.month == month and meeting.first_in_month)
    return bool(item["target_date"] and date.fromisoformat(item["target_date"]) <= meeting.date)
