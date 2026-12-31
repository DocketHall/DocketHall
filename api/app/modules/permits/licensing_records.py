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

"""The contractors and inspection programs, as the Licensing module uses them."""
from typing import Any

from ...offers import LicensingRecords
from ...tool_helpers import id_by_number
from .compliance import add_compliance_program, save_compliance_inspection
from .contractor_changes import add_contractor, edit_contractor
from .models import ComplianceProgramIn, ComplianceRecordInspectionIn, ContractorIn, ContractorPatch
from .queries import search_compliance_programs, search_contractors


def _contractor_id(license_number: str) -> int:
    return id_by_number("contractor_licenses", "license_number", license_number, "Contractor license")


def _add_contractor(fields: dict[str, Any], user: dict) -> dict:
    return add_contractor(ContractorIn(**fields), user)


def _edit_contractor(contractor_id: int, fields: dict[str, Any], user: dict) -> dict:
    return edit_contractor(contractor_id, ContractorPatch(**fields), user)


def _add_program(fields: dict[str, Any], user: dict) -> dict:
    return add_compliance_program(ComplianceProgramIn(**fields), user)


def _record_inspection(program_id: int, fields: dict[str, Any], user: dict) -> dict:
    return save_compliance_inspection(program_id, ComplianceRecordInspectionIn(**fields), user)


LICENSING_RECORDS = LicensingRecords(
    search_contractors=search_contractors,
    contractor_id=_contractor_id,
    add_contractor=_add_contractor,
    edit_contractor=_edit_contractor,
    search_programs=search_compliance_programs,
    add_program=_add_program,
    record_inspection=_record_inspection,
)
