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

"""Municipal Blog categories, rich-text posts, custom header text, RSS feeds, and resident comment moderation."""
from __future__ import annotations


"""Municipal Blog package."""
from fastapi import APIRouter

from .public import router as public_router
from .routes import router as staff_router, run_scheduled_publishing
from .schema import SCHEMA, bootstrap

router = APIRouter()
router.include_router(public_router, prefix="/api/blog", tags=["blog"])
router.include_router(staff_router, prefix="/api/blog", tags=["blog"])

__all__ = ["SCHEMA", "bootstrap", "router", "run_scheduled_publishing"]
