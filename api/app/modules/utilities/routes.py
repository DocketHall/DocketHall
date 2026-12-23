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

"""Utility billing: accounts, rates, bills, imports, mailing and county tax certification."""

from fastapi import APIRouter

from . import accounts, billing_routes, imports, mailing, rates, tax_certification
from .common import bootstrap

router = APIRouter(prefix="/api/utilities", tags=["utilities"])
# The order here is the order the routes are registered in.
for _part in (
    rates.settings_router,
    accounts.router,
    rates.calculate_router,
    billing_routes.generate_router,
    imports.router,
    billing_routes.batches_router,
    mailing.router,
    accounts.lifecycle_router,
    billing_routes.late_fees_router,
    tax_certification.router,
):
    router.include_router(_part)

__all__ = ["bootstrap", "router"]
