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
"""Fee schedule endpoints: the public list, and the staff screen for the fees that no module charges."""
from fastapi import APIRouter, Depends

from . import schedule
from .answers import CityFeeOut, PublicFeesOut
from .models import FeeIn, FeePatch
from ....answers import DeletedOut
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....registry import require_public_card_enabled

router = APIRouter(prefix="/api/fees", tags=["fees"])


@router.get("/public", dependencies=[Depends(require_public_card_enabled("fees"))], response_model=PublicFeesOut)
def get_fee_schedule():
    """Every fee of the city, by what it is for."""
    return schedule.public_schedule()


@router.get("", response_model=list[CityFeeOut])
def list_fees(_: dict = Depends(require_permission("pages.manage"))):
    return schedule.all_fees()


@router.post("", status_code=201, response_model=CityFeeOut)
def create_fee(body: FeeIn, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Adding fees")
    # audit-exempt: add_fee calls record_audit()
    return schedule.add_fee(body, user["username"])


@router.patch("/{fee_id}", response_model=CityFeeOut)
def update_fee(fee_id: int, body: FeePatch, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Changing fees")
    # audit-exempt: change_fee calls record_audit()
    return schedule.change_fee(fee_id, body, user["username"])


@router.delete("/{fee_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_fee(fee_id: int, user: dict = Depends(require_permission("pages.manage"))):
    require_not_demo_mode("Deleting fees")
    # audit-exempt: remove_fee calls record_audit()
    schedule.remove_fee(fee_id, user["username"])
    return {"deleted": True, "id": fee_id}
