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

"""Finding cases: the public log book, a resident's own complaints, the staff queue and the assistant's answers."""
from __future__ import annotations

from fastapi import HTTPException, Request

from ...auth.roles import has_permission
from ...civic_time import city_today
from ...db import pool
from ...rows import Conn, Row
from . import queries, work_order_queries
from .case_view import (
    adds_files_as,
    batch_fetch_activity,
    batch_fetch_docs,
    batch_fetch_messages,
    batch_fetch_reinspections,
    fetch_activity,
    fetch_docs,
    follows_own_cases,
    restricted_doc_counts,
    serialize_private,
    serialize_public,
)
from .city_code import linked_sections
from .numbers import CASE_NUMBERS

_PUBLIC_SEARCH = ("complaint_number", "subject_property_address", "ordinance_section", "conduct_description", "final_resolution")
_ASSISTANT_SEARCH = ("complaint_number", "subject_property_address", "ordinance_section", "conduct_description")
# Searched as well for those who may see who complained.
_COMPLAINANT = ("complainant_name", "complainant_email", "complainant_phone")
_STAFF_SEARCH = ("complaint_number", "subject_property_address", "subject_person_name", "ordinance_section", "conduct_description")


def public_log(text: str, status: str, ordinance: str, limit: int, offset: int) -> list[dict]:
    """The log book, without complainant names, contact info, internal notes or confidential files."""
    with pool.connection() as conn:
        # A new complaint names someone before anyone at the city has read it, so it waits for staff to move it on.
        rows = queries.find_cases(
            conn, limit, offset, text=text.strip(), text_columns=_PUBLIC_SEARCH,
            status=status.strip(), ordinance=ordinance.strip(), acted_on=True,
        )
        ids = [r["id"] for r in rows]
        docs = batch_fetch_docs(conn, ids, include_confidential=False)
        activity = batch_fetch_activity(conn, ids, include_internal=False)
    for doc in (d for docs_of_case in docs.values() for d in docs_of_case):
        del doc["pending_review"]
    return [serialize_public(r, docs=docs.get(r["id"], []), activity=activity.get(r["id"], [])) for r in rows]


def _read_public_case(number: str) -> dict | None:
    with pool.connection() as conn:
        row = queries.case_by_number(conn, number)
        if not row:
            return None
        docs = fetch_docs(conn, row["id"], include_confidential=False)
        activity = fetch_activity(conn, row["id"], include_internal=False)
    return serialize_public(row, docs=docs, activity=activity, messages=[])


def public_case(number: str, request: Request) -> dict:
    case = CASE_NUMBERS.find(number, request, _read_public_case)
    if not case:
        raise HTTPException(status_code=404, detail=f"Complaint '{number.strip().upper()}' not found")
    return case


def service_requests_of(user: dict, limit: int) -> list[dict]:
    """The 311 requests sent with the person's email address, once they have verified it."""
    email = (user.get("email") or "").strip()
    if not (user.get("email_verified") and email):
        return []
    with pool.connection() as conn:
        return [dict(r) for r in work_order_queries.reported_by(conn, email, limit)]


def filed_by(user: dict, limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = queries.find_cases(conn, limit, offset, filed_by=user["id"])
        ids = [r["id"] for r in rows]
        docs = batch_fetch_docs(conn, ids, include_confidential=False, include_pending=True, own_uploader=adds_files_as(user))
        activity = batch_fetch_activity(conn, ids, include_internal=False)
        messages = batch_fetch_messages(
            conn, ids, include_internal=False, include_sender=False,
            complainant_usernames={r["id"]: r["complainant_username"] or "" for r in rows},
        )
    return [
        serialize_private(
            r,
            docs=docs.get(r["id"], []),
            activity=activity.get(r["id"], []),
            messages=messages.get(r["id"], []),
            include_internal=False,
        )
        for r in rows
    ]


def staff_queue(user: dict, text: str, status: str, limit: int, offset: int) -> tuple[list[dict], dict]:
    """Cases for staff, and counts of every case whatever the filter.

    Who complained is shown, and searched, only with complaints.view_private.
    """
    private = has_permission(user, "complaints.view_private")
    with pool.connection() as conn:
        rows = queries.find_cases(
            conn, limit, offset, text=text.strip(),
            text_columns=(*_STAFF_SEARCH, *_COMPLAINANT) if private else _STAFF_SEARCH, status=status.strip(),
        )
        ids = [r["id"] for r in rows]
        names = {r["id"]: (r["complainant_username"] or "") for r in rows}
        docs = batch_fetch_docs(conn, ids, include_confidential=private, include_pending=private, own_uploader=adds_files_as(user))
        activity = batch_fetch_activity(
            conn, ids, include_internal=True, include_complainant_private=private, complainant_usernames=names
        )
        messages = batch_fetch_messages(
            conn, ids, include_internal=True, include_complainant_private=private, complainant_usernames=names
        )
        visits = batch_fetch_reinspections(conn, ids)
        sections = linked_sections(conn, [r["code_section_id"] for r in rows])
        hidden = restricted_doc_counts(conn, ids, user)
        orders = work_order_queries.orders_from_cases(conn, ids)
        counts = queries.case_counts(conn, city_today(conn).isoformat())
    items = [
        {
            **serialize_private(
                r,
                docs=docs.get(r["id"], []),
                activity=activity.get(r["id"], []),
                messages=messages.get(r["id"], []),
                include_internal=True,
                include_complainant_private=private,
                reinspections=visits.get(r["id"], []),
                linked_code_section=sections.get(r["code_section_id"]),
            ),
            "restricted_document_count": hidden.get(r["id"], 0),
            "work_orders": orders.get(r["id"], []),
        }
        for r in rows
    ]
    average = counts["avg_resolution_days"]
    return items, {
        "total": int(counts["total"] or 0),
        "open_count": int(counts["open_count"] or 0),
        "overdue_nov_count": int(counts["overdue_nov_count"] or 0),
        "avg_resolution_days": float(average) if average is not None else None,
    }


def cases_open_to(conn: Conn, user: dict, text: str, status: str, limit: int) -> list[Row]:
    """Cases for the assistant: every one for complaint managers, and for anyone else those they filed."""
    is_manager = has_permission(user, "complaints.manage")
    if not (is_manager or follows_own_cases(user)):
        return []
    return queries.find_cases(
        conn, limit, 0, text=text.strip(), text_columns=_ASSISTANT_SEARCH, status=status.strip().lower(),
        filed_by=None if is_manager else user["id"],
    )


def case_open_to(conn: Conn, user: dict, number: str) -> dict | None:
    """One case and its files for the assistant, or None when this person may not see it.

    Who complained and confidential files need complaints.view_private. History and messages are left out.
    """
    row = queries.case_by_number(conn, number.strip().upper())
    is_manager = has_permission(user, "complaints.manage")
    is_owner = bool(row and follows_own_cases(user) and row["complainant_user_id"] == user["id"])
    if not row or not (is_manager or is_owner):
        return None
    private = has_permission(user, "complaints.view_private")
    return serialize_private(
        row,
        docs=fetch_docs(conn, row["id"], include_confidential=private, include_pending=private or is_owner, own_uploader=adds_files_as(user)),
        include_internal=is_manager,
        include_complainant_private=private,
    )
