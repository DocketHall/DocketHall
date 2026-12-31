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

"""The routes of every part of payments."""
from fastapi import APIRouter

from .bill_import_routes import router as bill_imports_router
from .bill_pdfs import router as pdf_router
from .bills import payment_router
from .bills import router as bills_router
from .late_fees import router as late_fees_router
from .reconciliation import router as reconciliation_router
from .refunds import router as refunds_router
from .reversals import router as reversals_router
from .stripe_routes import router as stripe_router

router = APIRouter()
router.include_router(stripe_router, prefix="/api/payments", tags=["payments"])
# The order here is the order the bill routes are registered in.
for _part in (bills_router, bill_imports_router, late_fees_router, payment_router, refunds_router, reversals_router):
    router.include_router(_part, prefix="/api/payments", tags=["payments"])
router.include_router(pdf_router, prefix="/api/payments", tags=["payments"])
router.include_router(reconciliation_router, prefix="/api/payments", tags=["payments"])
