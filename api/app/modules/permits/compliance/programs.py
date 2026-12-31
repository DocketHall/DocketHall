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

"""Recurring rental and fire compliance programs: the list, changes and inspection results."""
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql

from ....answers.paging import Search
from ....saving.ask_first import ask_to_delete
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....values.civic_time import city_today
from ....values.dates import add_months, in_words, long_date, parse_optional_date, require_order
from ....db import pool
from ....values.field_errors import field_error
from ....messages.mail import send_direct_email
from ....db.rows import Conn, returned_row
from ....messages.told import was_told
from ....saving.two_editors import ask_before_overwriting
from .. import queries
from . import certificate as compliance_certificate
from .rows import row_to_comp_program
from ..licensing_staff import require_licensing_staff
from ..models import (
    COMPLIANCE_PROGRAM_STATUSES,
    COMPLIANCE_RESULTS,
    ComplianceProgramIn,
    ComplianceProgramPatch,
    ComplianceRecordInspectionIn,
)
from ..queries import _COMP_COLS
from ..renewals.bills import bills_that_stay, program_bill_start
from ....answers import DeletedOut
from ..staff_answers import ComplianceProgramOut

router = APIRouter()

@router.get("/compliance-programs", response_model=list[ComplianceProgramOut], response_model_exclude_unset=True)
def list_compliance_programs(
    q: Search = "",
    program_type: Annotated[str, Query(max_length=1000)] = "",
    status: Annotated[str, Query(max_length=64)] = "",
    _: dict = Depends(require_licensing_staff),
):
    pt = program_type.strip()
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = queries.compliance_programs(conn, q.strip(), pt, st)
    today = city_today()
    return [row_to_comp_program(r, today) for r in rows]


def _check_dates(last: date | None, due: date | None, today: date) -> None:
    if last and last > today:
        raise field_error("The last inspection date cannot be in the future.", "last_inspected_date")
    require_order(last, due, "The next inspection cannot be due before the last one.", "next_inspection_date")


def add_compliance_program(body: ComplianceProgramIn, user: dict) -> dict:
    """Add a property to a recurring inspection program."""
    addr = body.property_address.strip()
    st = body.status.strip().lower()
    if st not in COMPLIANCE_PROGRAM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    res = body.last_result.strip().lower()
    if res not in COMPLIANCE_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    last_d = parse_optional_date(body.last_inspected_date, "Last inspected date must be YYYY-MM-DD")
    next_d = parse_optional_date(body.next_inspection_date, "Next inspection date must be YYYY-MM-DD")
    with pool.connection() as conn:
        _check_dates(last_d, next_d, city_today(conn))
        row = returned_row(conn.execute(
            "INSERT INTO recurring_compliance_programs "
            "(program_type, property_address, parcel_id, unit_count, owner_name, "
            " local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
            " last_inspected_date, next_inspection_date, last_result, inspector, "
            " certificate_number, status, notes) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            f"RETURNING {_COMP_COLS}",
            (
                body.program_type.strip() or "Rental Housing",
                addr,
                body.parcel_id.strip(),
                max(1, body.unit_count),
                body.owner_name.strip(),
                body.local_agent_name.strip(),
                body.local_agent_phone,
                body.local_agent_email,
                max(1, body.cycle_months),
                last_d,
                next_d,
                res,
                body.inspector.strip(),
                body.certificate_number.strip(),
                st,
                body.notes.strip(),
            ),
        ))
        record_audit(user["username"], "permits.compliance_create", "recurring_compliance_programs", str(row["id"]), f"{body.program_type}: {addr}", conn=conn)
    return row_to_comp_program(row, city_today())


@router.post(
    "/compliance-programs", status_code=201, response_model=ComplianceProgramOut, response_model_exclude_unset=True,
)
def create_compliance_program(body: ComplianceProgramIn, user: dict = Depends(require_licensing_staff)):
    return add_compliance_program(body, user)


@router.patch("/compliance-programs/{prog_id}", response_model=ComplianceProgramOut, response_model_exclude_unset=True)
def update_compliance_program(
    prog_id: int,
    body: ComplianceProgramPatch,
    user: dict = Depends(require_licensing_staff),
):
    if body.status is not None and body.status.strip().lower() not in COMPLIANCE_PROGRAM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    if body.last_result is not None and body.last_result.strip().lower() not in COMPLIANCE_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    with pool.connection() as conn:
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        ask_before_overwriting(conn, "recurring_compliance_programs", body.model_dump(exclude_none=True), {"id": prog_id})
        last_d = parse_optional_date(body.last_inspected_date, "Last inspected date must be YYYY-MM-DD") if body.last_inspected_date is not None else cur["last_inspected_date"]
        next_d = parse_optional_date(body.next_inspection_date, "Next inspection date must be YYYY-MM-DD") if body.next_inspection_date is not None else cur["next_inspection_date"]
        # Dates saved before they were checked do not stop another change.
        if (last_d, next_d) != (cur["last_inspected_date"], cur["next_inspection_date"]):
            _check_dates(last_d, next_d, city_today(conn))
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET "
            "program_type = COALESCE(%s, program_type), "
            "property_address = COALESCE(%s, property_address), "
            "parcel_id = COALESCE(%s, parcel_id), "
            "unit_count = COALESCE(%s, unit_count), "
            "owner_name = COALESCE(%s, owner_name), "
            "local_agent_name = COALESCE(%s, local_agent_name), "
            "local_agent_phone = COALESCE(%s, local_agent_phone), "
            "local_agent_email = COALESCE(%s, local_agent_email), "
            "cycle_months = COALESCE(%s, cycle_months), "
            "last_inspected_date = %s, "
            "next_inspection_date = %s, "
            "last_result = COALESCE(%s, last_result), "
            "inspector = COALESCE(%s, inspector), "
            "certificate_number = COALESCE(%s, certificate_number), "
            "status = COALESCE(%s, status), "
            "notes = COALESCE(%s, notes), "
            # A new result needs a new decision about the certificate.
            "certificate_override_at = CASE WHEN COALESCE(%s, last_result) = last_result THEN certificate_override_at END, "
            "updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (
                body.program_type.strip() if body.program_type is not None else None,
                body.property_address.strip() if body.property_address is not None else None,
                body.parcel_id.strip() if body.parcel_id is not None else None,
                max(1, body.unit_count) if body.unit_count is not None else None,
                body.owner_name.strip() if body.owner_name is not None else None,
                body.local_agent_name.strip() if body.local_agent_name is not None else None,
                body.local_agent_phone,
                body.local_agent_email,
                max(1, body.cycle_months) if body.cycle_months is not None else None,
                last_d,
                next_d,
                body.last_result.strip().lower() if body.last_result is not None else None,
                body.inspector.strip() if body.inspector is not None else None,
                body.certificate_number.strip() if body.certificate_number is not None else None,
                body.status.strip().lower() if body.status is not None else None,
                body.notes.strip() if body.notes is not None else None,
                body.last_result.strip().lower() if body.last_result is not None else None,
                prog_id,
            ),
        ).fetchone()
        record_audit(user["username"], "permits.compliance_update", "recurring_compliance_programs", str(prog_id), f"Updated compliance program #{prog_id}", conn=conn)
    return row_to_comp_program(row, city_today())


def _tell_agent_of_failure(conn: Conn, program: dict) -> str:
    """Email what must be corrected, and by when, to the one address a program has. Answers whether they were emailed."""
    sent = send_direct_email(
        [program["local_agent_email"]],
        f"{program['program_type']} Inspection Not Passed — {program['property_address']}",
        f"Hello {program['local_agent_name'] or program['owner_name'] or 'Property Representative'},\n\n"
        f"{program['property_address']} did not pass its {program['program_type']} inspection on "
        f"{in_words(program['last_inspected_date'])}.\n\n"
        f"Corrections needed:\n{program['notes']}\n\n"
        f"What to do next: make the corrections, then contact City Hall to schedule a reinspection. "
        f"It is due by {in_words(program['next_inspection_date'])}.",
        link_path="/directory",
        conn=conn,
    )
    return was_told(program["local_agent_email"], sent)


def save_compliance_inspection(prog_id: int, body: ComplianceRecordInspectionIn, user: dict) -> dict:
    """Record an inspection result and set the next date."""
    res = body.result.strip().lower()
    if res not in ("passed", "failed", "conditional"):
        raise HTTPException(status_code=400, detail="Result must be passed, failed, or conditional")
    if res == "failed" and not body.notes.strip():
        raise field_error("Write in the notes what must be corrected.", "notes")
    given_d = parse_optional_date(body.inspected_date, "Inspection date must be YYYY-MM-DD")
    with pool.connection() as conn:
        insp_d = given_d or city_today(conn)
        if insp_d > city_today(conn):
            raise field_error("The inspection date cannot be in the future.", "inspected_date")
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        # The latest visit is what the property's status says, so an older one does not replace it.
        latest = cur["last_inspected_date"]
        if latest and insp_d < latest:
            raise field_error(
                f"An inspection on {long_date(latest)} is already recorded, so one dated before it cannot replace its result.",
                "inspected_date",
            )
        cycle_months = cur["cycle_months"] or 12
        next_d = add_months(insp_d, max(1, cycle_months)) if res == "passed" else (insp_d + timedelta(days=30))
        next_status = "active" if res == "passed" else ("non_compliant" if res == "failed" else cur["status"])
        cert_no = cur["certificate_number"] or (compliance_certificate.new_number(insp_d.year, prog_id) if res == "passed" else "")
        notes_val = body.notes.strip() if body.notes.strip() else cur["notes"]
        row = returned_row(conn.execute(
            "UPDATE recurring_compliance_programs SET "
            "last_inspected_date = %s, next_inspection_date = %s, last_result = %s, "
            "inspector = %s, status = %s, certificate_number = %s, notes = %s, "
            "certificate_override_at = NULL, updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (insp_d, next_d, res, body.inspector.strip() or user["username"], next_status, cert_no, notes_val, prog_id),
        ))
        saved = row_to_comp_program(row, city_today(conn))
        if res == "failed":
            saved["told"] = _tell_agent_of_failure(conn, saved)
        record_audit(user["username"], "permits.compliance_inspect", "recurring_compliance_programs", str(prog_id), f"Program #{prog_id} -> {res}", conn=conn)
    return saved


@router.post(
    "/compliance-programs/{prog_id}/record-inspection",
    response_model=ComplianceProgramOut, response_model_exclude_unset=True,
)
def record_compliance_inspection(
    prog_id: int,
    body: ComplianceRecordInspectionIn,
    user: dict = Depends(require_licensing_staff),
):
    return save_compliance_inspection(prog_id, body, user)


# Included here so that the certificate routes keep their place among the program routes.
router.include_router(compliance_certificate.router)


@router.delete("/compliance-programs/{prog_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_compliance_program(prog_id: int, user: dict = Depends(require_licensing_staff)):
    require_not_demo_mode("Deleting compliance programs")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM recurring_compliance_programs WHERE id = %s RETURNING program_type, property_address",
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        ask_to_delete(f"the {row['program_type']} program for {row['property_address']}", because=[bills_that_stay(conn, program_bill_start(prog_id))])  # a no, or no answer yet, takes the delete back
        record_audit(user["username"], "permits.compliance_delete", "recurring_compliance_programs", str(prog_id), f"Deleted compliance program #{prog_id}: {row['property_address']}", conn=conn)
    return {"deleted": True, "id": prog_id}
