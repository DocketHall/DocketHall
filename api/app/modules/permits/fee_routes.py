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

"""Permit fees."""
from fastapi import APIRouter, Depends, Request

from ...auth.sessions import require_permission
from .models import FeeEntryIn, FeeEntryPatch
from .fee_changes import FeeCalculateIn, calculate_fees, change_fee_entry, remove_fee_entry
from .fee_ledger import record_fee_entry
from .staff_answers import CalculatedFeesOut, PermitDetailOut

router = APIRouter()


@router.post("/{permit_id}/fees", status_code=201, response_model=PermitDetailOut, response_model_exclude_unset=True)
def add_fee_entry(
    permit_id: int,
    body: FeeEntryIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: save_fee_entry() calls record_audit()
    return record_fee_entry(permit_id, body, user, request=request)


@router.patch("/{permit_id}/fees/{entry_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def update_fee_entry(
    permit_id: int,
    entry_id: int,
    body: FeeEntryPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: change_fee_entry() calls record_audit()
    return change_fee_entry(permit_id, entry_id, body, user, request=request)


@router.delete("/{permit_id}/fees/{entry_id}", response_model=PermitDetailOut, response_model_exclude_unset=True)
def delete_fee_entry(
    permit_id: int,
    entry_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: remove_fee_entry() calls record_audit()
    return remove_fee_entry(permit_id, entry_id, user, request=request)


@router.post("/{permit_id}/fees/calculate", response_model=CalculatedFeesOut | PermitDetailOut, response_model_exclude_unset=True)
def calculate_permit_fees(
    permit_id: int,
    body: FeeCalculateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Calculate building permit + plan review fees from construction valuation or square footage."""
    # audit-exempt: calculate_fees() calls record_audit()
    return calculate_fees(permit_id, body, user, request=request)
