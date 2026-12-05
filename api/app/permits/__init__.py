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

from .compliance import router as compliance_router, run_daily_compliance_digest
from .documents import router as documents_router
from .fees_and_renewals import router as fees_router, run_recurring_renewals
from .helpers import _sync_permit_fee_totals
from .imports_and_contractors import router as imports_router
from .models import *  # noqa: F401,F403
from .reports import router as reports_router
from .routes import build_external_payment_url, router as core_router
from .schema import INSPECTION_RESULTS, PAYMENT_STATUSES, PERMIT_STATUSES, WORKFLOW_STATUSES, bootstrap
from .workflow_and_inspections import router as workflow_router

router = APIRouter()
router.include_router(core_router, prefix="/api/permits", tags=["permits"])
router.include_router(imports_router, prefix="/api/permits", tags=["permits"])
router.include_router(workflow_router, prefix="/api/permits", tags=["permits"])
router.include_router(fees_router, prefix="/api/permits", tags=["permits"])
router.include_router(compliance_router, prefix="/api/permits", tags=["permits"])
router.include_router(reports_router, prefix="/api/permits", tags=["permits"])
router.include_router(documents_router, prefix="/api/permits", tags=["permits"])

__all__ = [
    "INSPECTION_RESULTS",
    "PAYMENT_STATUSES",
    "PERMIT_STATUSES",
    "WORKFLOW_STATUSES",
    "_sync_permit_fee_totals",
    "bootstrap",
    "build_external_payment_url",
    "router",
    "run_daily_compliance_digest",
    "run_recurring_renewals",
]
