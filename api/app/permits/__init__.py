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

"""City Permitting package."""
from fastapi import APIRouter

from .application_routes import router as application_router
from .catalog_routes import router as catalog_router
from .compliance import router as compliance_router, run_daily_compliance_digest
from .contractor_routes import router as contractors_router
from .documents import router as documents_router
from .fee_routes import router as fees_router
from .fees import sync_permit_fee_totals
from .inspections import router as inspections_router
from .link_routes import router as links_router
from .messages import router as messages_router
from .notices import build_external_payment_url
from .parcels import router as parcels_router
from .public_hearing import router as public_hearing_router
from .renewals import permit_router as renew_router, router as renewals_router, run_recurring_renewals
from .reports import router as reports_router
from .routes import router as core_router
from .schema import INSPECTION_RESULTS, PAYMENT_STATUSES, PERMIT_STATUSES, WORKFLOW_STATUSES, bootstrap
from .spreadsheet_imports import router as imports_router
from .workflow_routes import router as workflow_router

router = APIRouter()
# The order here is the order the permit routes are registered in.
for _part in (
    catalog_router,
    application_router,
    core_router,
    links_router,
    parcels_router,
    imports_router,
    contractors_router,
    workflow_router,
    inspections_router,
    messages_router,
    renew_router,
    fees_router,
    public_hearing_router,
    renewals_router,
    compliance_router,
    reports_router,
    documents_router,
):
    router.include_router(_part, prefix="/api/permits", tags=["permits"])

__all__ = [
    "INSPECTION_RESULTS",
    "PAYMENT_STATUSES",
    "PERMIT_STATUSES",
    "WORKFLOW_STATUSES",
    "sync_permit_fee_totals",
    "bootstrap",
    "build_external_payment_url",
    "router",
    "run_daily_compliance_digest",
    "run_recurring_renewals",
]
