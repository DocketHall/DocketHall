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

"""A compliance program row as the screens, reports and papers read it."""
from datetime import date

from ....db.rows import Row


def has_passed(program: dict | Row) -> bool:
    """Whether the property may have a certificate that needs no reason."""
    return program["last_result"] == "passed" and program["status"] != "non_compliant"


def row_to_comp_program(r, today: date) -> dict:
    next_d = r["next_inspection_date"]
    days_until = (next_d - today).days if next_d else None
    # A reinspection that is late is as overdue as any other visit.
    if days_until is not None and days_until < 0 and r["status"] in ("active", "non_compliant"):
        due_status = "overdue"
    elif r["status"] != "active":
        due_status = r["status"]
    elif days_until is None:
        due_status = "unscheduled"
    elif days_until <= 30:
        due_status = "due_soon"
    else:
        due_status = "ok"
    return {
        "id": r["id"],
        "program_type": r["program_type"],
        "property_address": r["property_address"],
        "parcel_id": r["parcel_id"],
        "unit_count": r["unit_count"],
        "owner_name": r["owner_name"],
        "local_agent_name": r["local_agent_name"],
        "local_agent_phone": r["local_agent_phone"],
        "local_agent_email": r["local_agent_email"],
        "cycle_months": r["cycle_months"],
        "last_inspected_date": r["last_inspected_date"].isoformat() if r["last_inspected_date"] else "",
        "next_inspection_date": next_d.isoformat() if next_d else "",
        "last_result": r["last_result"],
        "inspector": r["inspector"],
        "certificate_number": r["certificate_number"],
        "status": r["status"],
        "notes": r["notes"],
        "due_status": due_status,
        "days_until_due": days_until,
        "certificate_state": "passed" if has_passed(r) else "override" if r["certificate_override_at"] else "needs_reason",
        "certificate_override_at": r["certificate_override_at"].isoformat() if r["certificate_override_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }
