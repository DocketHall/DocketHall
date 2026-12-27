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


"""The deadline of records requests, for the staff alerts."""
from collections.abc import Callable
from datetime import date, datetime

from ...dates import saved_date
from ...module_parts import DeadlineRule, OpenCase
from ...rows import Conn
from .links import request_link


def _open_requests(conn: Conn, last_day: Callable[[datetime], date]) -> list[OpenCase]:
    """Requests not answered yet. One with a due date of its own keeps it."""
    rows = conn.execute(
        "SELECT id, request_number, subject, department, status, due_date, assigned_to, created_at "
        "FROM public_records_requests "
        "WHERE status NOT IN ('fulfilled', 'closed', 'denied') "
        "ORDER BY created_at ASC LIMIT 500"
    ).fetchall()
    return [
        OpenCase(
            id=r["id"],
            reference=r["request_number"],
            title=r["subject"],
            detail=r["department"] or "Public Records",
            status=r["status"],
            due=saved_date(r["due_date"]) or last_day(r["created_at"]),
            assigned_to=r["assigned_to"],
            status_kind="records_request_status",
        )
        for r in rows
    ]


DEADLINE = DeadlineRule(
    key="foia_deadline",
    label="FOIA / Public Records Statutory Deadline",
    target_days=10,
    warning_days=3,
    permission="records.manage",
    link_to=request_link,
    open_cases=_open_requests,
    feature="foia_requests",
)
