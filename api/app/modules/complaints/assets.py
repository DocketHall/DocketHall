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

"""Municipal Asset Inventory & Preventive Maintenance Work Order endpoints. The rules are in ``asset_inventory``."""

from fastapi import APIRouter, Depends, Query

from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from . import asset_inventory
from .models import AssetIn, AssetPatch
from ...answers import DeletedOut
from .staff_answers import AssetPageOut, ComplaintAssetOut, MaintenanceOrdersOut

router = APIRouter()


@router.get("/assets", response_model=AssetPageOut, response_model_exclude_unset=True)
def list_assets(
    category: str = Query("", max_length=100),
    status: str = Query("", max_length=32),
    due_only: bool = Query(False),
    _: dict = Depends(require_permission("complaints.work_orders")),
):
    return asset_inventory.list_assets(category, status, due_only)


@router.post("/assets", status_code=201, response_model=ComplaintAssetOut, response_model_exclude_unset=True)
def create_asset(body: AssetIn, user: dict = Depends(require_permission("complaints.work_orders"))):
    # audit-exempt: add_asset calls record_audit()
    return asset_inventory.add_asset(body, user["username"])


@router.patch("/assets/{asset_id}", response_model=ComplaintAssetOut, response_model_exclude_unset=True)
def update_asset(
    asset_id: int,
    body: AssetPatch,
    user: dict = Depends(require_permission("complaints.work_orders")),
):
    # audit-exempt: edit_asset calls record_audit()
    return asset_inventory.edit_asset(asset_id, body, user)


@router.delete(
    "/assets/{asset_id}", dependencies=[Depends(require_permission("complaints.delete"))],
    response_model=DeletedOut, response_model_exclude_unset=True,
)
def delete_asset(asset_id: int, user: dict = Depends(require_permission("complaints.work_orders"))):
    # audit-exempt: asset_inventory.delete_asset calls record_audit()
    require_not_demo_mode("Deleting municipal assets")
    asset_inventory.delete_asset(asset_id, user)
    return {"deleted": True, "id": asset_id}


@router.post("/assets/generate-pm-orders", response_model=MaintenanceOrdersOut, response_model_exclude_unset=True)
def generate_due_pm_work_orders(user: dict = Depends(require_permission("complaints.work_orders"))):
    """Create preventive-maintenance work orders for all assets with maintenance due today or earlier."""
    # audit-exempt: order_due_maintenance calls record_audit()
    created = asset_inventory.order_due_maintenance(user)
    return {"created_count": len(created), "work_orders": created}
