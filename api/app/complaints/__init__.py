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

"""Administrative Complaints module (City Code Section 618): intake, private complainant
data protection (MN Stat. 13.44), public complaint log book, investigation reports,
Notice of Violation (<=60-day deadline), Council referral, and final resolution.
"""

"""Administrative Complaints package."""
from fastapi import APIRouter

from .assets import router as assets_router
from .enforcement import router as enforcement_router
from .public import router as public_router
from .routes import router as staff_router
from .schema import SCHEMA, VALID_STATUSES, bootstrap

router = APIRouter()
router.include_router(public_router, prefix="/api/complaints", tags=["complaints"])
router.include_router(staff_router, prefix="/api/complaints", tags=["complaints"])
router.include_router(enforcement_router, prefix="/api/complaints", tags=["complaints"])
router.include_router(assets_router, prefix="/api/complaints", tags=["complaints"])

__all__ = ["SCHEMA", "VALID_STATUSES", "bootstrap", "router"]
