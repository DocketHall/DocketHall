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

from .applications.routes import router as application_router
from .catalog.routes import router as catalog_router
from .inspections.certificates import router as certificates_router
from .compliance.programs import router as compliance_router
from .contractors.linking import router as contractor_linking_router
from .contractors.routes import router as contractors_router
from .documents.documents import router as documents_router
from .fees.receipt import router as fee_receipt_router
from .fees.routes import router as fees_router
from .documents.file_check_routes import router as file_checks_router
from .inspections.visits import router as inspections_router
from .link_routes import candidates_router as link_candidates_router, router as links_router
from .messages import router as messages_router
from .reports.operational import router as operational_report_router
from .parcels.views import router as parcel_views_router
from .parcels.records import router as parcels_router
from .review.agency_routes import router as agency_router
from .review.condition_routes import router as conditions_router
from .review.public_hearing import router as public_hearing_router
from .renewals.reminder_routes import router as reminders_router
from .renewals.renewing import permit_router as renew_router, router as renewals_router
from .reports.routes import router as reports_router
from .status.revocation_routes import router as revocation_router
from .routes import router as core_router
from .spreadsheet_imports import router as imports_router
from .review.workflow_routes import router as workflow_router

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
    contractor_linking_router,
    workflow_router,
    agency_router,
    conditions_router,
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
