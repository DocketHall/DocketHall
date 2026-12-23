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

from fastapi import APIRouter, Depends

from app.auth.sessions import require_permission
from app.db import pool

router = APIRouter(prefix="/api/garden-plots", tags=["garden plots"])


@router.get("/waitlist")
def list_waiting(_: dict = Depends(require_permission("garden_plots.manage"))):
    return []


@router.get("")
def list_plots(_: dict = Depends(require_permission("garden_plots.manage"))):
    with pool.connection() as conn:
        rows = conn.execute("SELECT id, name, size_sq_ft FROM garden_plots ORDER BY id").fetchall()
    return [{"id": r["id"], "name": r["name"], "size_sq_ft": r["size_sq_ft"]} for r in rows]
