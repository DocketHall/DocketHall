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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Core permit catalog, application, review, workflow, inspection, and message routes."""
"""Links between permits, such as one that must be issued before another."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ...env import settings as env_settings
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from .loading import check_permit_access, get_permit_or_404
from .models import PermitLinkIn
from .schema import FINISHED_PERMIT_STATUSES

router = APIRouter()
# Apart from the other link routes: it is registered later, with the routes that search across permits.
candidates_router = APIRouter()


_MAX_LINKS_PER_PERMIT = env_settings.max_links_per_permit


@router.post("/{permit_id}/links")
def add_permit_link(
    permit_id: int,
    body: PermitLinkIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    if body.related_permit_id == permit_id:
        raise HTTPException(status_code=400, detail="Cannot link a permit to itself")
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        cur = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        check_permit_access(cur, user)
        if not is_mgr:
            if cur["status"] in FINISHED_PERMIT_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot link permits on a {cur['status']} permit",
                )
            if body.relationship in ("enables", "enabled_by") and cur["status"] != "draft":
                raise HTTPException(
                    status_code=403,
                    detail="Prerequisite permit links can only be added by staff after submission",
                )
            link_row = conn.execute(
                "SELECT COUNT(*) FROM permit_links WHERE source_permit_id = %s OR target_permit_id = %s",
                (permit_id, permit_id),
            ).fetchone()
            link_count = link_row[0] if link_row else 0
            if isinstance(link_count, int) and link_count >= _MAX_LINKS_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of linked permits reached ({_MAX_LINKS_PER_PERMIT})",
                )
        other = conn.execute(
            "SELECT id, applicant_user_id, permit_number FROM permits WHERE id = %s",
            (body.related_permit_id,),
        ).fetchone()
        if not other:
            raise HTTPException(status_code=404, detail="Related permit not found")
        if not is_mgr and other["applicant_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
        if body.relationship == "enabled_by":
            src_id, tgt_id, ltype = body.related_permit_id, permit_id, "enables"
        elif body.relationship == "enables":
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "enables"
        else:
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "related"
        conn.execute(
            "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type, notes) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (source_permit_id, target_permit_id, link_type) DO NOTHING",
            (src_id, tgt_id, ltype, body.notes.strip()),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Linked Permit', %s, %s)",
            (permit_id, user["username"], f"{body.relationship} -> {other['permit_number']}"),
        )
        record_audit(
            user["username"],
            "permits.link_added",
            "permits",
            str(permit_id),
            f"{body.relationship} -> {other['permit_number']}",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.delete("/{permit_id}/links/{link_id}")
def delete_permit_link(
    permit_id: int,
    link_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_not_demo_mode("Deleting permit links")
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn, conn.transaction():
        cur = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        check_permit_access(cur, user)
        link = conn.execute(
            "SELECT id, source_permit_id, target_permit_id, link_type "
            "FROM permit_links WHERE id = %s AND (source_permit_id = %s OR target_permit_id = %s)",
            (link_id, permit_id, permit_id),
        ).fetchone()
        if not link:
            raise HTTPException(status_code=404, detail="Permit link not found")
        if not is_mgr:
            if cur["status"] != "draft":
                raise HTTPException(status_code=403, detail="Only staff can remove permit links after submission")
            if (link["link_type"] or "").lower() == "enables":
                raise HTTPException(status_code=403, detail="Prerequisite permit links can only be removed by staff")
            other_id = link["target_permit_id"] if link["source_permit_id"] == permit_id else link["source_permit_id"]
            other = conn.execute(
                "SELECT applicant_user_id FROM permits WHERE id = %s",
                (other_id,),
            ).fetchone()
            if not other or other["applicant_user_id"] != user["id"]:
                raise HTTPException(status_code=403, detail="Cannot remove a link to another applicant's permit")
        conn.execute("DELETE FROM permit_links WHERE id = %s", (link_id,))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Unlinked Permit', %s, %s)",
            (permit_id, user["username"], f"Removed {link['link_type']} link #{link_id}"),
        )
        record_audit(
            user["username"],
            "permits.link_deleted",
            "permit_links",
            link_id,
            f"Removed {link['link_type']} link #{link_id} from permit #{permit_id}",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@candidates_router.get("/link-candidates")
def list_link_candidates(
    q: Annotated[str, Query(max_length=200)] = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        if is_mgr:
            if q.strip():
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE permit_number ILIKE %s OR property_address ILIKE %s OR project_name ILIKE %s OR permit_type_name ILIKE %s "
                    "ORDER BY id DESC LIMIT 50",
                    (ql, ql, ql, ql),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits ORDER BY id DESC LIMIT 50"
                ).fetchall()
        else:
            if q.strip():
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE applicant_user_id = %s AND (permit_number ILIKE %s OR property_address ILIKE %s OR project_name ILIKE %s OR permit_type_name ILIKE %s) "
                    "ORDER BY id DESC LIMIT 50",
                    (user["id"], ql, ql, ql, ql),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE applicant_user_id = %s ORDER BY id DESC LIMIT 50",
                    (user["id"],),
                ).fetchall()
    return [
        {
            "id": r["id"],
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "project_name": r["project_name"],
            "status": r["status"],
        }
        for r in rows
    ]
