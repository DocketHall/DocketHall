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

"""What the city holds about one property, and the map of parcels."""
import logging
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql

from ....values.dates import day_text
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import CITY_TIMEZONE_SQL, city_today
from ....db import pool
from ....values.money import format_cents
from ....registry.offers import CodeCases
from ....registry import find_offer, is_feature_enabled
from ....db.rows import Conn, Row
from ..compliance.rows import row_to_comp_program
from ..access import SUBMITTED_AT
from ..queries import _COMP_COLS
from ..schema import FINISHED_PERMIT_STATUSES
from ..staff_answers import MapParcelOut, PropertyProfileOut

logger = logging.getLogger(__name__)
router = APIRouter()

def _address_match_pattern(address: str) -> str:
    """Case-insensitive regex for one address, with or without a unit or city after it.

    "12 Cedar Lane" matches "12 Cedar Lane, Unit 2" but not "312 Cedar Lane" or "12 Cedar Lane North".
    """
    words = r"\s+".join(re.escape(w) for w in address.split())
    return rf"^\s*{words}\.?\s*($|[,#(;]|(apt|apartment|unit|suite|ste|bldg|building|lot|fl|floor|rm|room)[.\s])"


def _find_parcel(conn: Conn, pid: str, addr: str) -> Row | None:
    """The registered parcel with this parcel ID, or else at this address."""
    parcel_row = None
    if pid:
        parcel_row = conn.execute(
            "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
            "zoning_district, latitude, longitude "
            "FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s)",
            (pid,),
        ).fetchone()
    if not parcel_row and addr:
        parcel_row = conn.execute(
            "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
            "zoning_district, latitude, longitude "
            "FROM permit_parcels WHERE address ~* %s ORDER BY (LOWER(TRIM(address)) = LOWER(%s)) DESC, id ASC LIMIT 1",
            (_address_match_pattern(addr), addr),
        ).fetchone()
    return parcel_row


def _permits_at(conn: Conn, parcel: Row | None, pid: str, address_re: str) -> list[Row]:
    clauses = []
    params: list = []
    if parcel:
        clauses.append("property_id = %s")
        params.append(parcel["id"])
    if pid:
        clauses.append("LOWER(parcel_id) = LOWER(%s)")
        params.append(pid)
    if address_re:
        clauses.append("property_address ~* %s")
        params.append(address_re)

    return conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, status, "
        "       applicant_name, contractor_name, contractor_license, property_address, "
        f"       parcel_id, estimated_value_cents, fee_amount_cents, payment_status, {SUBMITTED_AT}, issued_at "
        f"FROM permits WHERE ({' OR '.join(clauses)}) ORDER BY id DESC",
        params,
    ).fetchall() if clauses else []


def _inspections_of(conn: Conn, permit_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT i.id, i.permit_id, p.permit_number, i.inspection_type, i.scheduled_date, "
        "       i.inspector, i.result, i.notes, i.completed_at "
        "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
        "WHERE i.permit_id = ANY(%s) ORDER BY i.id DESC",
        (permit_ids,),
    ).fetchall() if permit_ids else []


def _programs_at(conn: Conn, pid: str, address_re: str) -> list[Row]:
    clauses = []
    params: list = []
    if pid:
        clauses.append(sql.SQL("LOWER(parcel_id) = LOWER(%s)"))
        params.append(pid)
    if address_re:
        clauses.append(sql.SQL("property_address ~* %s"))
        params.append(address_re)
    return conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE ({}) ORDER BY id DESC").format(
            sql.SQL(_COMP_COLS), sql.SQL(" OR ").join(clauses)
        ),
        params,
    ).fetchall() if clauses and is_feature_enabled("permits", "compliance_programs") else []


def _code_cases_at(conn: Conn, user: dict, address_re: str) -> list[dict]:
    """Code enforcement cases at the address, for someone who may see them."""
    code_cases: list[dict] = []
    cases = find_offer(CodeCases) if address_re and has_permission(user, "complaints.manage") else None
    if cases:
        try:
            with conn.transaction():
                for case in cases.at_address(conn, address_re):
                    code_cases.append({
                        "id": case.id,
                        "complaint_number": case.complaint_number,
                        "subject_property_address": case.subject_property_address,
                        "ordinance_section": case.ordinance_section,
                        "status": case.status,
                        "enforcement_stage": case.enforcement_stage or "intake",
                        "nov_compliance_deadline": day_text(case.nov_compliance_deadline),
                        "reinspection_date": day_text(case.reinspection_date),
                        "citation_amount": format_cents(case.citation_amount_cents),
                        "conduct_description": case.conduct_description,
                        "created_at": case.created_at.isoformat(),
                    })
        except Exception:
            logger.warning("Could not read related complaints", exc_info=True)
    return code_cases


def _surveys_of(conn: Conn, parcel_row: Row | None) -> list[dict]:
    if not parcel_row:
        return []
    rows = conn.execute(
        "SELECT ps.id, ps.property_id, ps.permit_id, p.permit_number, ps.survey_type, "
        "       ps.survey_date, ps.surveyor_name, ps.filename, ps.notes, ps.uploaded_by, ps.created_at "
        "FROM property_surveys ps "
        "LEFT JOIN permits p ON p.id = ps.permit_id "
        "WHERE ps.property_id = %s "
        f"ORDER BY COALESCE(ps.survey_date, (ps.created_at AT TIME ZONE {CITY_TIMEZONE_SQL})::date) DESC, ps.id DESC",
        (parcel_row["id"],),
    ).fetchall()
    return [
        {
            "id": sr["id"],
            "property_id": sr["property_id"],
            "permit_id": sr["permit_id"],
            "permit_number": sr["permit_number"] or "",
            "survey_type": sr["survey_type"] or "other",
            "survey_date": sr["survey_date"].isoformat() if sr["survey_date"] else None,
            "surveyor_name": sr["surveyor_name"] or "",
            "filename": sr["filename"] or "",
            "notes": sr["notes"] or "",
            "uploaded_by": sr["uploaded_by"] or "",
            "created_at": sr["created_at"].isoformat() if sr["created_at"] else None,
        }
        for sr in rows
    ]


def _parcel_payload(parcel_row: Row | None, pid: str, addr: str) -> dict:
    """The registered parcel, or a blank one with what is known about the property."""
    if parcel_row:
        return {
            "id": parcel_row["id"],
            "parcel_id": parcel_row["parcel_id"],
            "address": parcel_row["address"],
            "building_name": parcel_row["building_name"],
            "suite_name": parcel_row["suite_name"],
            "owner_name": parcel_row["owner_name"],
            "lot": parcel_row["lot"],
            "block": parcel_row["block"],
            "section": parcel_row["section"],
            "notes": parcel_row["notes"],
            "zoning_district": parcel_row["zoning_district"] or "",
            "latitude": parcel_row["latitude"],
            "longitude": parcel_row["longitude"],
        }
    return {
        "id": None,
        "parcel_id": pid,
        "address": addr,
        "building_name": "",
        "suite_name": "",
        "owner_name": "",
        "lot": "",
        "block": "",
        "section": "",
        "notes": "",
        "zoning_district": "",
        "latitude": None,
        "longitude": None,
    }


def _permit_payload(r: Row) -> dict:
    return {
        "id": r["id"],
        "permit_number": r["permit_number"],
        "permit_type_name": r["permit_type_name"],
        "permit_use_name": r["permit_use_name"],
        "status": r["status"],
        "applicant_name": r["applicant_name"],
        "contractor_name": r["contractor_name"],
        "contractor_license": r["contractor_license"],
        "property_address": r["property_address"],
        "parcel_id": r["parcel_id"],
        "estimated_value": format_cents(r["estimated_value_cents"]),
        "fee_amount": format_cents(r["fee_amount_cents"]),
        "payment_status": r["payment_status"],
        "submitted_at": r["submitted_at"].isoformat() if r["submitted_at"] else None,
        "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
    }


def _inspection_payload(r: Row) -> dict:
    return {
        "id": r["id"],
        "permit_id": r["permit_id"],
        "permit_number": r["permit_number"],
        "inspection_type": r["inspection_type"],
        "scheduled_date": day_text(r["scheduled_date"]),
        "inspector": r["inspector"],
        "result": r["result"],
        "notes": r["notes"],
        "completed_at": r["completed_at"].isoformat() if r["completed_at"] else None,
    }


@router.get("/parcels/profile", response_model=PropertyProfileOut, response_model_exclude_unset=True)
def get_property_profile(
    parcel_id: Annotated[str, Query(max_length=500)] = "",
    address: Annotated[str, Query(max_length=500)] = "",
    user: dict = Depends(require_permission("permits.manage")),
):
    """Unified Property & Parcel Profile linking Permits, Inspections, Compliance Programs, and Code Enforcement."""
    pid = parcel_id.strip()
    addr = address.strip()
    if not pid and not addr:
        raise HTTPException(status_code=400, detail="Provide parcel_id or address")

    with pool.connection() as conn:
        today = city_today(conn)
        parcel_row = _find_parcel(conn, pid, addr)
        eff_pid = pid or (parcel_row["parcel_id"] if parcel_row else "")
        eff_addr = addr or (parcel_row["address"] if parcel_row else "")
        eff_addr_re = _address_match_pattern(eff_addr) if eff_addr.strip() else ""
        permits_rows = _permits_at(conn, parcel_row, eff_pid, eff_addr_re)
        insp_rows = _inspections_of(conn, [r["id"] for r in permits_rows])
        comp_rows = _programs_at(conn, eff_pid, eff_addr_re)
        code_cases = _code_cases_at(conn, user, eff_addr_re)
        surveys_list = _surveys_of(conn, parcel_row)

    return {
        "found": bool(parcel_row or permits_rows or comp_rows or code_cases),
        "parcel": _parcel_payload(parcel_row, eff_pid, eff_addr),
        "permits": [_permit_payload(r) for r in permits_rows],
        "surveys": surveys_list,
        "inspections": [_inspection_payload(r) for r in insp_rows],
        "compliance_programs": [row_to_comp_program(r, today) for r in comp_rows],
        "code_enforcement": code_cases,
    }


@router.get("/parcels/map", response_model=list[MapParcelOut], response_model_exclude_unset=True)
def get_parcels_map(user: dict = Depends(require_permission("permits.manage"))):
    """Return registered parcels with coordinates, zoning, and permit/code counts for the interactive SVG GIS viewer."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district, latitude, longitude "
            "FROM permit_parcels ORDER BY id ASC"
        ).fetchall()
        p_counts = {row["property_id"]: row["n"] for row in conn.execute(
            "SELECT property_id, COUNT(*) AS n FROM permits WHERE property_id IS NOT NULL AND status <> ALL(%s) GROUP BY property_id",
            (list(FINISHED_PERMIT_STATUSES),),
        ).fetchall()}
        ce_counts: dict[str, int] | None = {}  # None when they could not be counted
        cases = find_offer(CodeCases) if has_permission(user, "complaints.manage") else None
        if cases:
            try:
                with conn.transaction():
                    ce_counts = cases.open_by_address(conn)
            except Exception:
                logger.warning("Could not count open complaints by address", exc_info=True)
                ce_counts = None
    out = []
    for r in rows:
        pid = r["parcel_id"] or ""
        addr = r["address"] or ""
        out.append({
            "id": r["id"],
            "parcel_id": pid,
            "address": addr,
            "owner_name": r["owner_name"] or "",
            "zoning_district": r["zoning_district"] or "",
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "active_permits": p_counts.get(r["id"], 0),
            "open_code_cases": None if ce_counts is None else ce_counts.get(addr.lower(), 0),
        })
    return out
