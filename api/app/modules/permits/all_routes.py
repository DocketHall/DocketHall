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

"""Every permit route, in the order they are registered."""
from fastapi import APIRouter

from .application_routes import router as application_router
from .catalog_routes import router as catalog_router
from .certificates import router as certificates_router
from .compliance import router as compliance_router
from .contractor_routes import router as contractors_router
from .documents import router as documents_router
from .fee_receipt import router as fee_receipt_router
from .fee_routes import router as fees_router
from .file_check_routes import router as file_checks_router
from .inspections import router as inspections_router
from .link_routes import candidates_router as link_candidates_router, router as links_router
from .messages import router as messages_router
from .operational_report import router as operational_report_router
from .parcel_views import router as parcel_views_router
from .parcels import router as parcels_router
from .public_hearing import router as public_hearing_router
from .reminder_routes import router as reminders_router
from .renewals import permit_router as renew_router, router as renewals_router
from .reports import router as reports_router
from .revocation_routes import router as revocation_router
from .routes import router as core_router
from .spreadsheet_imports import router as imports_router
from .workflow_routes import router as workflow_router

router = APIRouter()
# The order here is the order the permit routes are registered in.
for _part in (
    catalog_router,
    application_router,
    core_router,
    revocation_router,
    links_router,
    parcels_router,
    imports_router,
    contractors_router,
    workflow_router,
    inspections_router,
    messages_router,
    renew_router,
    fees_router,
    fee_receipt_router,
    public_hearing_router,
    renewals_router,
    compliance_router,
    parcel_views_router,
    reminders_router,
    operational_report_router,
    link_candidates_router,
    reports_router,
    documents_router,
    file_checks_router,
    certificates_router,
):
    router.include_router(_part, prefix="/api/permits", tags=["permits"])
