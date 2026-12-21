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

"""AI tools that run the same code as the matching REST route.

Checks, notifications and history therefore cannot differ between the assistant and the app. Each
function manages its own database connection, because some steps must happen after the commit.
"""

from __future__ import annotations

import math

from fastapi import HTTPException
from pydantic import ValidationError

from ..audit import record_audit
from ..db import pool


def _find_permit(pnum: str) -> tuple[int, str] | None:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)", (pnum,)
        ).fetchone()


def _update_permit_status(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.helpers import apply_permit_status_change, notify_permit_status_change

    pnum = str(args.get("permit_number") or "").strip()
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    # Overrides stay a staff decision on the permit page, so none are offered here.
    with pool.connection() as conn, conn.transaction():
        change = apply_permit_status_change(
            conn,
            permit[0],
            str(args.get("status") or "").strip().lower(),
            user,
            review_notes=str(args.get("notes") or "").strip() or None,
        )
    notify_permit_status_change(change)
    return (
        {"ok": True, "permit_id": change["id"], "permit_number": change["permit_number"], "status": change["status"]},
        {"summary": f"Updated {change['permit_number']} status to {change['status']}", "route": "/app/permits-review"},
    )


def _add_permit_fee(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.fees_and_renewals import add_fee_entry
    from ..permits.models import FeeEntryIn

    try:
        amount = float(args["amount_dollars"])
    except (TypeError, ValueError):
        return {"ok": False, "error": "Invalid amount_dollars"}, None
    if not math.isfinite(amount) or amount <= 0 or amount > 1_000_000.0:
        return {"ok": False, "error": "amount_dollars must be a finite value between $0.01 and $1,000,000"}, None
    etype = str(args.get("entry_type") or "fee").strip().lower()
    if etype not in {"fee", "payment", "refund", "waiver", "adjustment"}:
        return {"ok": False, "error": f"Invalid entry_type '{etype}'"}, None
    pnum = str(args["permit_number"]).strip()
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    add_fee_entry(
        permit[0],
        FeeEntryIn(
            entry_type=etype,
            description=str(args["description"]),
            amount_dollars=amount,
            notes=str(args.get("notes") or ""),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "permit_id": permit[0], "permit_number": permit[1], "amount_cents": int(round(amount * 100))},
        {"summary": f"Added ${amount:.2f} {etype} to {permit[1]}", "route": "/app/permits-review"},
    )


def _finalize_agenda(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.routes import finalize_agenda, notify_agenda_finalized

    with pool.connection() as conn, conn.transaction():
        agenda, newly_finalized = finalize_agenda(conn, int(args["agenda_id"]), user)
    if newly_finalized:
        notify_agenda_finalized(agenda, user)
    verb = "Finalized agenda" if newly_finalized else "Already finalized: agenda"
    return (
        {"ok": True, "agenda_id": agenda["id"], "title": agenda["title"], "status": agenda["status"]},
        {"summary": f"{verb} #{agenda['id']}: {agenda['title']}", "route": f"/app/agendas/{agenda['id']}"},
    )


def _assign_todo_to_agenda(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.backlog import assign_backlog_item_to_agenda

    agenda_id = int(args["agenda_id"])
    section = str(args.get("section_name") or "").strip() or "New Business"
    with pool.connection() as conn, conn.transaction():
        item_id = assign_backlog_item_to_agenda(conn, int(args["todo_id"]), agenda_id, user, section=section)
        title = conn.execute("SELECT title FROM agenda_items WHERE id = %s", (item_id,)).fetchone()[0]
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": title},
        {"summary": f"Assigned '{title}' to agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def _decide_council_submission(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.council_submissions import (
        AcceptSubmissionIn,
        DeclineSubmissionIn,
        accept_council_submission,
        decline_council_submission,
    )

    decision = str(args["decision"]).strip().lower()
    if decision not in ("accept", "decline"):
        return {"ok": False, "error": "Invalid decision. Must be 'accept' or 'decline'."}, None
    sub_id = int(args["submission_id"])
    if decision == "decline":
        decline_council_submission(
            sub_id, DeclineSubmissionIn(review_note=str(args.get("review_note") or "")), None, user
        )
        return (
            {"ok": True, "submission_id": sub_id, "status": "declined"},
            {"summary": f"Declined submission #{sub_id}", "route": "/app/council"},
        )
    if args.get("agenda_id") is None:
        return {"ok": False, "error": "agenda_id is required to accept a submission"}, None
    res = accept_council_submission(sub_id, AcceptSubmissionIn(agenda_id=int(args["agenda_id"])), None, user)
    return (
        {"ok": True, "submission_id": sub_id, **res},
        {
            "summary": f"Accepted submission #{sub_id} onto agenda #{res['agenda_id']}",
            "route": f"/app/agendas/{res['agenda_id']}",
        },
    )


def _update_code_section(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..codification.routes import SectionPatch, update_section

    section_id = args.get("section_id")
    number = str(args.get("section_number") or "").strip()
    if section_id is None and not number:
        return {"ok": False, "error": "Either section_id or section_number is required"}, None
    if section_id is None:
        with pool.connection() as conn:
            matches = conn.execute(
                "SELECT id FROM code_sections WHERE LOWER(section_number) = LOWER(%s) LIMIT 2", (number,)
            ).fetchall()
        if not matches:
            return {"ok": False, "error": "Code section not found"}, None
        if len(matches) > 1:
            return {"ok": False, "error": f"Multiple code sections match '{number}'; specify section_id"}, None
        section_id = matches[0][0]
    fields = {
        k: args[k] for k in ("title", "body", "summary", "ordinance_ref", "is_published") if args.get(k) is not None
    }
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    changes_text = any(k in fields for k in ("title", "body", "ordinance_ref"))
    row = update_section(
        int(section_id),
        SectionPatch(**fields, change_summary="Section updated via AI assistant" if changes_text else ""),
        None,
        user,
    )
    return (
        {"ok": True, "section_id": row["id"], "section_number": row["section_number"], "title": row["title"]},
        {"summary": f"Updated code section {row['section_number']}: {row['title']}", "route": "/app/codification"},
    )


def _update_foia_request(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..records import FOIA_STATUSES, FoiaRequestPatch, update_foia_request

    fields = {k: str(args[k]) for k in ("status", "assigned_to", "response_notes") if args.get(k) is not None}
    status = fields.get("status", "").strip().lower()
    if "status" in fields and status not in FOIA_STATUSES:
        return {"ok": False, "error": f"Invalid status '{status}'. Must be one of: {', '.join(FOIA_STATUSES)}"}, None
    fee = args.get("fee_estimate") if args.get("fee_estimate") is not None else args.get("estimated_fee")
    if fee is not None:
        fields["fee_estimate"] = str(fee)
    number = str(args["request_number"]).strip()
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT id FROM public_records_requests WHERE request_number = %s", (number,)
        ).fetchone()
    if not found:
        return {"ok": False, "error": f"FOIA request {number} not found"}, None
    row = update_foia_request(found[0], FoiaRequestPatch(**fields), user)
    return (
        {"ok": True, "request_id": row["id"], "request_number": row["request_number"], "status": row["status"]},
        {"summary": f"Updated FOIA {row['request_number']} ({row['status']})", "route": "/app/records-repo"},
    )


REST_ACTIONS = {
    "update_permit_status": _update_permit_status,
    "add_permit_fee": _add_permit_fee,
    "finalize_agenda": _finalize_agenda,
    "assign_todo_to_agenda": _assign_todo_to_agenda,
    "decide_council_submission": _decide_council_submission,
    "update_code_section": _update_code_section,
    "update_foia_request": _update_foia_request,
}


def run_rest_action(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    """Run one of REST_ACTIONS and report a refused request as a plain error message."""
    try:
        result, card = REST_ACTIONS[name](args, user)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None
    except ValidationError as exc:
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first.get("loc", ()))
        return {"ok": False, "error": f"{field}: {first.get('msg', 'invalid value')}"}, None
    if card:
        card = {"tool": name, **card}
        record_audit(user["username"], f"ai.{name}", "ai_tool", "", card["summary"])
    return result, card
