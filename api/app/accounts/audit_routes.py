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

"""Reading the audit log. Kept apart from the audit package so that writing an entry does not pull in sign-in."""
from fastapi import APIRouter, Depends, Query

from ..answers.paging import Search
from ..audit import entry_categories, find_entries
from ..audit.names import CATEGORY_NAMES
from ..auth.sessions import require_admin
from ..db import pool
from ..answers import Answer

router = APIRouter(prefix="/api/audit", tags=["audit"])


class AuditLogItemOut(Answer):
    id: int
    actor_username: str
    action: str
    target_type: str
    target_id: str
    summary: str
    created_at: str


class AuditLogPageOut(Answer):
    target_types: list[str]
    category_names: dict[str, str]
    has_more: bool
    items: list[AuditLogItemOut]


@router.get("", response_model=AuditLogPageOut, response_model_exclude_unset=True)
def list_audit_log(
    q: Search = "",
    target_type: str = Query("", max_length=64),
    limit: int = Query(200, ge=1, le=500),
    before_id: int = Query(0, ge=0, description="Only events older than this id (for paging)"),
    _: dict = Depends(require_admin),
):
    with pool.connection() as conn:
        rows = find_entries(conn, q, limit + 1, category=target_type.strip(), before_id=before_id)  # one more shows whether older ones exist
        types = entry_categories(conn)
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "target_types": types,
        "category_names": CATEGORY_NAMES,
        "has_more": has_more,
        "items": [
            {
                "id": r["id"],
                "actor_username": r["actor_username"],
                "action": r["action"],
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "summary": r["summary"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            }
            for r in rows
        ],
    }
