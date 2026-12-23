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
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import sql
from typing import Annotated
from pydantic import BaseModel, Field, field_validator

from ..audit import record_audit
from ..blog_utils import validate_email_field
from ..civic_time import CITY_TODAY_SQL, city_today
from ..auth.sessions import current_user, require_permission
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..db import pool
from ..field_errors import field_error
from ..registry import is_public_card_enabled, require_public_card_enabled
from ..mail import send_notification_email


from .helpers import (
    ComplaintCreateIn,
    _SELECT_COLS,
    batch_fetch_activity,
    batch_fetch_docs,
    batch_fetch_linked_code_sections,
    batch_fetch_messages,
    batch_fetch_reinspections,
    create_complaint_row,
    fetch_activity,
    fetch_docs,
    iso_or_empty,
    load_staff_case,
    public_activity_note,
    restricted_doc_counts,
    serialize_private,
    serialize_public,
)
from .schema import _DEFAULT_ORDINANCE_PRESETS, load_complaint_settings, check_finite_coord
from psycopg.types.json import Jsonb
from psycopg.errors import ForeignKeyViolation
from .. import mail, webhooks
from ..paging import PAGE_SIZE, Limit, Offset, cut_page
from .models import (
    ComplaintSettingsOut,
    FiledComplaintOut,
    PublicComplaintLogOut,
    PublicComplaintOut,
    WorkOrderOut,
    WorkOrderStatusOut,
)
from ..rows import Conn, returned_row

router = APIRouter()

class ComplaintSettingsIn(BaseModel):
    code_citation: str = Field(default="", max_length=200)
    privacy_statute: str = Field(default="", max_length=200)
    max_compliance_days: int = 60
    ordinance_presets: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=lambda: list(_DEFAULT_ORDINANCE_PRESETS), max_length=200)


@router.get("/settings", response_model=ComplaintSettingsOut, response_model_exclude_unset=True)
def get_complaint_settings(request: Request):
    if not is_public_card_enabled("complaints"):
        user = current_user(request)
        if not user or not has_permission(user, "complaints.manage"):
            raise HTTPException(status_code=404, detail="Not found")
    with pool.connection() as conn:
        return load_complaint_settings(conn)


@router.put("/settings")
def update_complaint_settings(
    body: ComplaintSettingsIn,
    user: dict = Depends(require_permission("complaints.manage")),
):

    with pool.connection() as conn, conn.transaction():
        # Settings left out of the request keep their saved value.
        merged = {**load_complaint_settings(conn), **body.model_dump(include=body.model_fields_set)}
        max_days = max(0, min(3650, int(merged["max_compliance_days"])))
        presets = [str(p).strip() for p in merged["ordinance_presets"] if str(p).strip()]
        if not presets:
            presets = list(_DEFAULT_ORDINANCE_PRESETS)
        conn.execute(
            "INSERT INTO complaint_settings "
            "(id, code_citation, privacy_statute, max_compliance_days, ordinance_presets, updated_at) "
            "VALUES (1, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "code_citation = EXCLUDED.code_citation, "
            "privacy_statute = EXCLUDED.privacy_statute, "
            "max_compliance_days = EXCLUDED.max_compliance_days, "
            "ordinance_presets = EXCLUDED.ordinance_presets, "
            "updated_at = now()",
            (merged["code_citation"].strip(), merged["privacy_statute"].strip(), max_days, Jsonb(presets)),
        )
        res = load_complaint_settings(conn)
    record_audit(user["username"], "complaints.settings.update", "complaint_settings", "1", "Updated complaint settings")
    return res


@router.post("/public", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=FiledComplaintOut, response_model_exclude_unset=True)
def file_public_complaint(body: ComplaintCreateIn, request: Request):
    """Public / anonymous complaint filing endpoint (no fee, confidential complainant protection)."""
    user = current_user(request)
    return create_complaint_row(body, user, allow_staff_channel=False, request=request)


@router.post("")
def file_complaint(
    body: ComplaintCreateIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Authenticated complaint filing (resident/applicant or staff logging an oral complaint)."""
    # audit-exempt: logged in complaint_activity_log via create_complaint_row
    is_staff = has_permission(user, "complaints.manage")
    return create_complaint_row(body, user, allow_staff_channel=is_staff, request=request)


@router.get("/public-log", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=PublicComplaintLogOut, response_model_exclude_unset=True)
def public_complaint_log(
    response: Response,
    q: str = Query("", max_length=120),
    status: str = Query("", max_length=32),
    ordinance: str = Query("", max_length=120),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Public Complaint Log Book (Section 618.025).
    Complainant names, contact info, internal notes, and confidential files are stripped.
    """
    # A new complaint names someone before anyone at the city has read it, so it waits for staff to move it on.
    clauses = [sql.SQL("status <> 'submitted'")]
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            sql.SQL(
                "(complaint_number ILIKE %s OR subject_property_address ILIKE %s "
                "OR ordinance_section ILIKE %s OR conduct_description ILIKE %s "
                "OR final_resolution ILIKE %s)"
            )
        )
        params.extend([like, like, like, like, like])
    if status.strip():
        clauses.append(sql.SQL("status = %s"))
        params.append(status.strip())
    if ordinance.strip():
        clauses.append(sql.SQL("ordinance_section ILIKE %s"))
        params.append(f"%{ordinance.strip()}%")

    where_sql = sql.SQL(" AND ").join(clauses)
    params.extend([limit + 1, offset])
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE {} ORDER BY id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_SELECT_COLS), where_sql
            ),
            params,
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        ids = [r["id"] for r in rows]
        docs_by_cid: dict[int, list[dict]] = {}
        act_by_cid: dict[int, list[dict]] = {}
        if ids:
            doc_rows = conn.execute(
                "SELECT id, complaint_id, doc_category, is_confidential, title, filename, "
                "       content_type, size_bytes, uploaded_by, created_at "
                "FROM complaint_documents "
                "WHERE complaint_id = ANY(%s) AND is_confidential = FALSE AND pending_review = FALSE "
                "ORDER BY id ASC",
                (ids,),
            ).fetchall()
            for dr in doc_rows:
                docs_by_cid.setdefault(dr["complaint_id"], []).append({
                    "id": dr["id"],
                    "complaint_id": dr["complaint_id"],
                    "doc_category": dr["doc_category"],
                    "is_confidential": dr["is_confidential"],
                    "title": dr["title"],
                    "filename": dr["filename"],
                    "content_type": dr["content_type"],
                    "size_bytes": dr["size_bytes"],
                    "uploaded_by": "",
                    "created_at": iso_or_empty(dr["created_at"]),
                })
            act_rows = conn.execute(
                "SELECT id, complaint_id, action, actor_username, is_internal, note, created_at "
                "FROM complaint_activity_log "
                "WHERE complaint_id = ANY(%s) AND is_internal = FALSE "
                "ORDER BY id DESC",
                (ids,),
            ).fetchall()
            for ar in act_rows:
                act_by_cid.setdefault(ar["complaint_id"], []).append({
                    "id": ar["id"],
                    "complaint_id": ar["complaint_id"],
                    "action": ar["action"],
                    "actor_username": "",
                    "is_internal": ar["is_internal"],
                    "note": public_activity_note(ar["action"], ar["note"]),
                    "created_at": iso_or_empty(ar["created_at"]),
                })
        items = [
            serialize_public(r, docs=docs_by_cid.get(r["id"], []), activity=act_by_cid.get(r["id"], []))
            for r in rows
        ]
    return {"items": items}


@router.get("/public-lookup", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=PublicComplaintOut, response_model_exclude_unset=True)
def public_complaint_lookup(number: str = Query(..., min_length=3, max_length=64)):
    """Public status lookup by COM-YYYY-XXXX tracking number (MN Stat. 13.44 compliant)."""
    num = number.strip().upper()
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE UPPER(complaint_number) = %s").format(
                sql.SQL(_SELECT_COLS)
            ),
            (num,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Complaint '{num}' not found")
        docs = fetch_docs(conn, row["id"], include_confidential=False)
        act = fetch_activity(conn, row["id"], include_internal=False)
    return serialize_public(row, docs=docs, activity=act, messages=[])


@router.get("/mine")
def my_complaints(
    response: Response, limit: Limit = 200, offset: Offset = 0,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Complaints filed by the current logged-in user."""
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE complainant_user_id = %s ORDER BY id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_SELECT_COLS)
            ),
            (user["id"], limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        ids = [r["id"] for r in rows]
        docs_by_cid = batch_fetch_docs(conn, ids, include_confidential=False, include_pending=True, own_uploader=user["username"])
        act_by_cid = batch_fetch_activity(conn, ids, include_internal=False)
        msgs_by_cid = batch_fetch_messages(conn, ids, include_internal=False, include_sender=False,
            complainant_usernames={r["id"]: r["complainant_username"] or "" for r in rows},
        )
        items = [
            serialize_private(
                r,
                docs=docs_by_cid.get(r["id"], []),
                activity=act_by_cid.get(r["id"], []),
                messages=msgs_by_cid.get(r["id"], []),
                include_internal=False,
            )
            for r in rows
        ]
    return {"items": items}


@router.get("")
def list_complaints_staff(
    response: Response,
    q: str = Query("", max_length=120),
    status: str = Query("", max_length=32),
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Staff complaint queue; confidential complainant fields require complaints.view_private."""
    can_view_private = has_permission(user, "complaints.view_private")
    clauses = [sql.SQL("1=1")]
    params: list = []
    if q.strip():
        like = f"%{q.strip()}%"
        if can_view_private:
            clauses.append(
                sql.SQL(
                    "(complaint_number ILIKE %s OR subject_property_address ILIKE %s "
                    "OR subject_person_name ILIKE %s OR complainant_name ILIKE %s "
                    "OR ordinance_section ILIKE %s OR conduct_description ILIKE %s)"
                )
            )
            params.extend([like, like, like, like, like, like])
        else:
            clauses.append(
                sql.SQL(
                    "(complaint_number ILIKE %s OR subject_property_address ILIKE %s "
                    "OR subject_person_name ILIKE %s "
                    "OR ordinance_section ILIKE %s OR conduct_description ILIKE %s)"
                )
            )
            params.extend([like, like, like, like, like])
    if status.strip():
        clauses.append(sql.SQL("status = %s"))
        params.append(status.strip())
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE {} ORDER BY id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_SELECT_COLS), where_sql
            ),
            (*params, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        ids = [r["id"] for r in rows]
        cnames = {r["id"]: (r["complainant_username"] or "") for r in rows}
        sec_ids = [r["code_section_id"] for r in rows if r["code_section_id"]]
        docs_by_cid = batch_fetch_docs(conn, ids, include_confidential=can_view_private, include_pending=True)
        act_by_cid = batch_fetch_activity(
            conn,
            ids,
            include_internal=True,
            include_complainant_private=can_view_private,
            complainant_usernames=cnames,
        )
        msgs_by_cid = batch_fetch_messages(
            conn,
            ids,
            include_internal=True,
            include_sender=True,
            include_complainant_private=can_view_private,
            complainant_usernames=cnames,
        )
        reinsps_by_cid = batch_fetch_reinspections(conn, ids)
        code_secs_by_id = batch_fetch_linked_code_sections(conn, sec_ids)
        items = [
            serialize_private(
                r,
                docs=docs_by_cid.get(r["id"], []),
                activity=act_by_cid.get(r["id"], []),
                messages=msgs_by_cid.get(r["id"], []),
                include_internal=True,
                include_complainant_private=can_view_private,
                reinspections=reinsps_by_cid.get(r["id"], []),
                linked_code_section=code_secs_by_id.get(r["code_section_id"]) if r["code_section_id"] else None,
            )
            for r in rows
        ]
        hidden_docs = restricted_doc_counts(conn, ids, can_view_private)
        for item in items:
            item["restricted_document_count"] = hidden_docs.get(item["id"], 0)
        today_str = city_today(conn).isoformat()
        agg = returned_row(conn.execute(
            "SELECT "
            "  COUNT(*) AS total, "
            "  COUNT(*) FILTER (WHERE status NOT IN ('resolved', 'dismissed')) AS open_count, "
            "  COUNT(*) FILTER (WHERE status = 'notice_of_violation' AND COALESCE(BTRIM(nov_compliance_deadline), '') <> '' AND BTRIM(nov_compliance_deadline) < %s) AS overdue_nov_count, "
            "  ROUND(AVG(GREATEST(0.0, EXTRACT(EPOCH FROM (COALESCE(resolved_at, updated_at) - created_at)) / 86400.0)) "
            "        FILTER (WHERE status IN ('resolved', 'dismissed') AND created_at IS NOT NULL AND COALESCE(resolved_at, updated_at) IS NOT NULL)::numeric, 1) AS avg_resolution_days "
            "FROM complaints",
            (today_str,),
        ))

    total = int(agg["total"] or 0)
    open_count = int(agg["open_count"] or 0)
    overdue_nov_count = int(agg["overdue_nov_count"] or 0)
    avg_resolution_days = float(agg["avg_resolution_days"]) if agg["avg_resolution_days"] is not None else None
    return {
        "items": items,
        "stats": {
            "total": total,
            "open_count": open_count,
            "overdue_nov_count": overdue_nov_count,
            "avg_resolution_days": avg_resolution_days,
        },
    }


@router.get("/{complaint_id:int}")
def get_complaint_staff(complaint_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    """One case for the staff workspace, whatever page or filter the queue is showing."""
    with pool.connection() as conn:
        return load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))


# ------------------------------------------------------------------ Public Works 311 Service Requests & Work Orders

WO_PRIORITIES = ("low", "normal", "high", "emergency")
WO_STATUSES = ("open", "assigned", "in_progress", "completed", "cancelled")


class WorkOrderIn(BaseModel):
    category: str = Field(default="Pothole / Street", max_length=120)
    asset_id: str = Field(default="", max_length=120)
    asset_record_id: int | None = None
    location: str = Field(default="", max_length=300)
    description: str = Field(..., max_length=5000)
    priority: str = Field(default="normal", max_length=32)
    assigned_crew: str = Field(default="", max_length=200)
    estimated_cost: str = Field(default="", max_length=64)
    reporter_name: str = Field(default="", max_length=200)
    reporter_email: str = Field(default="", max_length=254)
    source_complaint_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("reporter_email")(validate_email_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)


class WorkOrderPatch(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    priority: str | None = Field(default=None, max_length=32)
    assigned_crew: str | None = Field(default=None, max_length=200)
    asset_id: str | None = Field(default=None, max_length=120)
    asset_record_id: int | None = None
    estimated_cost: str | None = Field(default=None, max_length=64)
    completion_notes: str | None = Field(default=None, max_length=5000)


_WO_COLS = (
    "id, work_order_number, source_complaint_id, category, asset_id, location, "
    "description, priority, status, assigned_crew, estimated_cost, reporter_name, "
    "reporter_email, completion_notes, completed_at, created_at, updated_at, latitude, longitude, asset_record_id"
)


def _row_to_wo(r) -> dict:
    return {
        "id": r["id"],
        "work_order_number": r["work_order_number"],
        "source_complaint_id": r["source_complaint_id"],
        "category": r["category"],
        "asset_id": r["asset_id"],
        "location": r["location"],
        "description": r["description"],
        "priority": r["priority"],
        "status": r["status"],
        "assigned_crew": r["assigned_crew"],
        "estimated_cost": r["estimated_cost"],
        "reporter_name": r["reporter_name"],
        "reporter_email": r["reporter_email"],
        "completion_notes": r["completion_notes"],
        "completed_at": iso_or_empty(r["completed_at"]),
        "created_at": iso_or_empty(r["created_at"]),
        "updated_at": iso_or_empty(r["updated_at"]),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "asset_record_id": r["asset_record_id"],
    }


def create_work_order_row(conn: Conn, body: WorkOrderIn) -> dict:
    desc = body.description.strip()
    if not desc:
        raise field_error("Description is required", "description")
    prio = body.priority.strip().lower()
    if prio not in WO_PRIORITIES:
        prio = "normal"
    yr = city_today(conn).year
    tmp = f"WO-{yr}-{secrets.token_hex(4).upper()}"

    if (
        body.source_complaint_id is not None
        and not conn.execute("SELECT 1 FROM complaints WHERE id = %s", (body.source_complaint_id,)).fetchone()
    ):
        raise HTTPException(status_code=400, detail="Referenced complaint not found")
    resolved_asset_id = body.asset_id.strip()
    if body.asset_record_id is not None:
        arow = conn.execute("SELECT asset_tag FROM municipal_assets WHERE id = %s", (body.asset_record_id,)).fetchone()
        if not arow:
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found")
        if not resolved_asset_id:
            resolved_asset_id = arow["asset_tag"]
    try:
        row = returned_row(conn.execute(
            "INSERT INTO public_works_orders "
            "(work_order_number, source_complaint_id, category, asset_id, location, description, "
            " priority, assigned_crew, estimated_cost, reporter_name, reporter_email, latitude, longitude, asset_record_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                tmp,
                body.source_complaint_id,
                body.category.strip() or "Pothole / Street",
                resolved_asset_id,
                body.location.strip(),
                desc,
                prio,
                body.assigned_crew.strip(),
                body.estimated_cost.strip(),
                body.reporter_name.strip(),
                body.reporter_email.strip(),
                body.latitude,
                body.longitude,
                body.asset_record_id,
            ),
        ))
    except ForeignKeyViolation as exc:
        raise HTTPException(status_code=400, detail="Referenced complaint or municipal asset not found") from exc
    final_num = f"WO-{yr}-{row['id']:04d}-{secrets.token_hex(4).upper()}"
    full = conn.execute(
        sql.SQL("UPDATE public_works_orders SET work_order_number = %s WHERE id = %s RETURNING {}").format(
            sql.SQL(_WO_COLS)
        ),
        (final_num, row["id"]),
    ).fetchone()
    wo = _row_to_wo(full)
    webhooks.dispatch_webhook_event("work_order.created", {"id": wo["id"], "work_order_number": wo["work_order_number"], "category": wo["category"], "location": wo["location"]}, conn=conn)
    return wo


class PublicWorkOrderIn(BaseModel):
    category: str = Field(default="Pothole / Street", max_length=120)
    location: str = Field(default="", max_length=300)
    description: str = Field(..., max_length=5000)
    reporter_name: str = Field(default="", max_length=200)
    reporter_email: str = Field(default="", max_length=254)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("reporter_email")(validate_email_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)


@router.post("/work-orders/public", status_code=201, dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=WorkOrderOut, response_model_exclude_unset=True)
def submit_public_311_request(body: PublicWorkOrderIn, request: Request):
    sanitized = WorkOrderIn(
        category=body.category,
        location=body.location,
        description=body.description,
        priority="normal",
        reporter_name=body.reporter_name,
        reporter_email=body.reporter_email,
        latitude=body.latitude,
        longitude=body.longitude,
    )
    with pool.connection() as conn, conn.transaction():
        wo = create_work_order_row(conn, sanitized)
        send_notification_email(
            "complaints_work_order",
            f"[DocketHall] New 311 Request: {wo['work_order_number']}",
            f"Category: {wo['category']}\nLocation: {wo['location']}\nDescription: {wo['description']}",
            link_path="/app#complaints-manage/work_orders",
            request=request,
            conn=conn,
        )
    return wo


@router.get("/work-orders/public-lookup", dependencies=[Depends(require_public_card_enabled("complaints"))], response_model=WorkOrderStatusOut, response_model_exclude_unset=True)
def lookup_public_311_request(work_order_number: str = Query("", max_length=64)):
    num = work_order_number.strip().upper()
    if not num:
        raise HTTPException(status_code=400, detail="Work order number is required")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT work_order_number, category, location, priority, status, assigned_crew, completion_notes, completed_at, created_at "
            "FROM public_works_orders WHERE UPPER(work_order_number) = %s",
            (num,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Work order not found")
    return {
        "work_order_number": row["work_order_number"],
        "category": row["category"],
        "location": row["location"],
        "priority": row["priority"],
        "status": row["status"],
        "assigned_crew": row["assigned_crew"],
        "completion_notes": row["completion_notes"],
        "completed_at": iso_or_empty(row["completed_at"]),
        "created_at": iso_or_empty(row["created_at"]),
    }


@router.get("/work-orders")
def list_work_orders(
    response: Response,
    status: str = "",
    _: dict = Depends(require_permission("complaints.manage")),
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
):
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM public_works_orders WHERE (%s = '' OR status = %s) ORDER BY id DESC LIMIT %s OFFSET %s").format(
                sql.SQL(_WO_COLS)
            ),
            (st, st, limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_wo(r) for r in rows]


def add_work_order(body: WorkOrderIn, user: dict) -> dict:
    """Add a work order for staff."""
    with pool.connection() as conn:
        wo = create_work_order_row(conn, body)
        record_audit(
            user["username"],
            "complaints.wo_create",
            "public_works_orders",
            str(wo["id"]),
            f"{wo['work_order_number']} ({wo['category']})",
            conn=conn,
        )
    return wo


@router.post("/work-orders", status_code=201)
def create_work_order_staff(body: WorkOrderIn, user: dict = Depends(require_permission("complaints.manage"))):
    return add_work_order(body, user)


def edit_work_order(wo_id: int, body: WorkOrderPatch, user: dict) -> dict:
    """Change a work order, and tell the person who reported it when work starts or ends."""
    next_status = body.status.strip().lower() if body.status is not None else None
    next_priority = body.priority.strip().lower() if body.priority is not None else None
    if next_status is not None and next_status not in WO_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid work order status")
    if next_priority is not None and next_priority not in WO_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid work order priority")

    comp_clause = sql.SQL(", completed_at = COALESCE(completed_at, now())") if next_status == "completed" else sql.SQL("")
    with pool.connection() as conn, conn.transaction():
        if (
            body.asset_record_id is not None
            and not conn.execute("SELECT id FROM municipal_assets WHERE id = %s", (body.asset_record_id,)).fetchone()
        ):
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found")
        try:
            row = conn.execute(
                sql.SQL(
                    "UPDATE public_works_orders SET "
                    "status = COALESCE(%s, status), "
                    "priority = COALESCE(%s, priority), "
                    "assigned_crew = COALESCE(%s, assigned_crew), "
                    "asset_id = COALESCE(%s, asset_id), "
                    "asset_record_id = COALESCE(%s, asset_record_id), "
                    "estimated_cost = COALESCE(%s, estimated_cost), "
                    "completion_notes = COALESCE(%s, completion_notes), "
                    "updated_at = now(){} "
                    "WHERE id = %s RETURNING {}"
                ).format(comp_clause, sql.SQL(_WO_COLS)),
                (
                    next_status,
                    next_priority,
                    body.assigned_crew.strip() if body.assigned_crew is not None else None,
                    body.asset_id.strip() if body.asset_id is not None else None,
                    body.asset_record_id,
                    body.estimated_cost.strip() if body.estimated_cost is not None else None,
                    body.completion_notes.strip() if body.completion_notes is not None else None,
                    wo_id,
                ),
            ).fetchone()
        except ForeignKeyViolation as exc:
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found") from exc
        if not row:
            raise HTTPException(status_code=404, detail="Work order not found")
        if next_status == "completed" and row["asset_record_id"]:
            conn.execute(
                "UPDATE municipal_assets SET "
                f"last_maintained_at = {CITY_TODAY_SQL}, "
                "next_maintenance_due = CASE WHEN maintenance_interval_days > 0 "
                f"  THEN {CITY_TODAY_SQL} + (maintenance_interval_days * INTERVAL '1 day')::interval "
                "  ELSE next_maintenance_due END, "
                "updated_at = now() "
                "WHERE id = %s",
                (row["asset_record_id"],),
            )
        record_audit(
            user["username"],
            "complaints.wo_update",
            "public_works_orders",
            str(wo_id),
            f"Updated {row['work_order_number']} -> {row['status']}",
            conn=conn,
        )
        if next_status == "completed":
            webhooks.dispatch_webhook_event("work_order.completed", {"id": row["id"], "work_order_number": row["work_order_number"], "category": row["category"], "location": row["location"]}, conn=conn)
        if row["reporter_email"] and "@" in row["reporter_email"] and next_status in ("in_progress", "completed"):
            mail.send_direct_email(
                [row["reporter_email"]],
                f"[DocketHall] 311 Request {row['work_order_number']} — {row['status'].replace('_', ' ').title()}",
                f"Hello {row['reporter_name'] or 'Resident'},\n\nYour 311 service request ({row['work_order_number']} at {row['location']}) is now '{row['status']}'.\n\n{row['completion_notes'] or ''}",
                link_path="/#complaints",
                conn=conn,
            )
    return _row_to_wo(row)


@router.patch("/work-orders/{wo_id}")
def update_work_order(wo_id: int, body: WorkOrderPatch, user: dict = Depends(require_permission("complaints.manage"))):
    return edit_work_order(wo_id, body, user)


@router.delete("/work-orders/{wo_id}")
def delete_work_order(wo_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    require_not_demo_mode("Deleting work orders")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM public_works_orders WHERE id = %s RETURNING work_order_number", (wo_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Work order not found")
        record_audit(
            user["username"],
            "complaints.wo_delete",
            "public_works_orders",
            str(wo_id),
            f"Deleted {row['work_order_number']}",
            conn=conn,
        )
    return {"deleted": True, "id": wo_id}
