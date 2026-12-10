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

"""Configurable Native Online Payments via Stripe Checkout REST API."""

"""Online payments, municipal billing, receipts, and GL reconciliation package."""
from fastapi import APIRouter

from .bills import (
    _BILL_COLS,
    _row_to_bill,
    router as bills_router,
    run_daily_late_fees_and_delinquency,
    upsert_citation_bill,
)
from .pdf_and_reconciliation import (
    _render_bill_pdf,
    _render_utility_batch_pdf,
    _render_utility_statement_pdf,
    router as pdf_router,
)
from .schema import SCHEMA, _get_active_stripe_secrets, _parse_cents, _stripe_request, bootstrap
from .stripe_routes import router as stripe_router

router = APIRouter()
router.include_router(stripe_router, prefix="/api/payments", tags=["payments"])
router.include_router(bills_router, prefix="/api/payments", tags=["payments"])
router.include_router(pdf_router, prefix="/api/payments", tags=["payments"])

__all__ = [
    "SCHEMA",
    "_BILL_COLS",
    "_get_active_stripe_secrets",
    "_parse_cents",
    "_render_utility_statement_pdf",
    "_render_bill_pdf",
    "_render_utility_batch_pdf",
    "_row_to_bill",
    "_stripe_request",
    "bootstrap",
    "router",
    "run_daily_late_fees_and_delinquency",
    "upsert_citation_bill",
]
