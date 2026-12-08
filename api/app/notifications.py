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

"""Role-aware pending action items & notification resolution endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from . import auth
from .db import pool

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_notification_resolutions (
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item_key    TEXT NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, item_key)
);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
        conn.commit()


class ResolveOneIn(BaseModel):
    item_key: str


class ResolveManyIn(BaseModel):
    item_keys: list[str]


def _require_user(request: Request) -> dict:
    user = auth.current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def _table_exists(cur, table_name: str) -> bool:
    cur.execute("SELECT to_regclass(%s) IS NOT NULL", (table_name,))
    row = cur.fetchone()
    return bool(row and row[0])


def _permit_label(permit_number: str, property_address: str, permit_type_name: str) -> str:
    num = permit_number or "Permit"
    addr = (property_address or "").strip()
    ptype = (permit_type_name or "").strip()
    if addr:
        return f"{num} · {addr}"
    if ptype:
        return f"{num} · {ptype}"
    return num


def _snippet(text: str, limit: int = 90) -> str:
    clean = " ".join((text or "").split()).strip()
    if len(clean) > limit:
        return clean[: limit - 1].rstrip() + "…"
    return clean


@router.get("/pending")
def list_pending_notifications(request: Request):
    """Return unresolved action items tailored to the signed-in user's role & permissions."""
    user = _require_user(request)
    uid = int(user["id"])
    username = (user.get("username") or "").strip()
    role = (user.get("role") or "").strip()
    is_resident = role in ("applicant", "read_only")
    can_manage_permits = auth.has_permission(user, "permits.manage")
    can_manage_agendas = auth.has_permission(user, "agendas.manage")

    items: list[dict] = []
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT item_key FROM user_notification_resolutions WHERE user_id = %s",
                (uid,),
            )
            resolved_keys = {r[0] for r in cur.fetchall()}

            cur.execute("SELECT title FROM users WHERE id = %s", (uid,))
            title_row = cur.fetchone()
            user_title = (title_row[0] if title_row else "") or ""

            has_permits = _table_exists(cur, "permits")
            has_steps = _table_exists(cur, "permit_workflow_steps")
            has_msgs = _table_exists(cur, "permit_messages")
            has_council_subs = _table_exists(cur, "council_submissions")

            # 1. Resident / Applicant own-permit action items
            if has_permits and (is_resident or not can_manage_permits):
                cur.execute(
                    """
                    SELECT id, permit_number, property_address, permit_type_name,
                           status, payment_status, fee_amount, updated_at
                    FROM permits
                    WHERE applicant_user_id = %s
                      AND (
                        (status = 'approved' AND payment_status = 'unpaid')
                        OR status = 'needs_info'
                        OR (status IN ('approved', 'issued') AND updated_at > now() - interval '14 days')
                      )
                    ORDER BY updated_at DESC
                    LIMIT 25
                    """,
                    (uid,),
                )
                for pid, pnum, addr, ptype, status, pay_status, fee, updated_at in cur.fetchall():
                    label = _permit_label(pnum, addr, ptype)
                    ts = updated_at.isoformat() if updated_at else ""
                    if status == "approved" and pay_status == "unpaid":
                        fee_txt = f" ({fee})" if (fee or "").strip() else ""
                        items.append({
                            "key": f"permit-pay-{pid}",
                            "category": "permits",
                            "badge": "Payment Due",
                            "severity": "urgent",
                            "title": label,
                            "detail": f"Approved — fee payment{fee_txt} required to issue permit.",
                            "route": f"#my-permits/{pid}",
                            "created_at": ts,
                        })
                    elif status == "needs_info":
                        items.append({
                            "key": f"permit-info-{pid}",
                            "category": "permits",
                            "badge": "Info Needed",
                            "severity": "urgent",
                            "title": label,
                            "detail": "Staff requested additional information or revisions.",
                            "route": f"#my-permits/{pid}",
                            "created_at": ts,
                        })
                    elif status in ("approved", "issued"):
                        items.append({
                            "key": f"permit-status-{pid}-{status}",
                            "category": "permits",
                            "badge": "Issued" if status == "issued" else "Approved",
                            "severity": "action",
                            "title": label,
                            "detail": f"Your permit has been {status}.",
                            "route": f"#my-permits/{pid}",
                            "created_at": ts,
                        })

                if has_msgs:
                    cur.execute(
                        """
                        SELECT DISTINCT ON (pm.permit_id)
                               pm.id, pm.permit_id, p.permit_number, p.property_address,
                               p.permit_type_name, pm.sender_username, pm.body, pm.created_at
                        FROM permit_messages pm
                        JOIN permits p ON p.id = pm.permit_id
                        WHERE p.applicant_user_id = %s
                          AND pm.is_internal = FALSE
                          AND LOWER(pm.sender_username) <> LOWER(%s)
                          AND pm.created_at > now() - interval '14 days'
                        ORDER BY pm.permit_id, pm.id DESC
                        LIMIT 20
                        """,
                        (uid, username),
                    )
                    for mid, pid, pnum, addr, ptype, sender, body, created_at in cur.fetchall():
                        items.append({
                            "key": f"permit-res-msg-{mid}",
                            "category": "permits",
                            "badge": "New Message",
                            "severity": "action",
                            "title": _permit_label(pnum, addr, ptype),
                            "detail": f"From @{sender}: {_snippet(body)}",
                            "route": f"#my-permits/{pid}",
                            "created_at": created_at.isoformat() if created_at else "",
                        })

            # 2. Staff / Reviewer: workflow steps routed to them
            if not is_resident and has_steps and has_permits:
                title_pattern = f"%{user_title.strip()}%" if user_title.strip() else ""
                cur.execute(
                    """
                    SELECT ws.id, ws.permit_id, p.permit_number, p.property_address,
                           p.permit_type_name, ws.step_name, ws.department, ws.status, ws.created_at
                    FROM permit_workflow_steps ws
                    JOIN permits p ON p.id = ws.permit_id
                    WHERE ws.status IN ('pending', 'in_progress')
                      AND p.status NOT IN ('denied', 'closed')
                      AND (
                        LOWER(ws.assigned_to) = LOWER(%s)
                        OR (
                          %s <> ''
                          AND ws.assigned_to = ''
                          AND (ws.department ILIKE %s OR ws.step_name ILIKE %s)
                        )
                      )
                    ORDER BY ws.created_at DESC
                    LIMIT 25
                    """,
                    (username, title_pattern, title_pattern, title_pattern),
                )
                for sid, pid, pnum, addr, ptype, step_name, dept, st, created_at in cur.fetchall():
                    dept_info = f" ({dept})" if dept else ""
                    items.append({
                        "key": f"permit-step-{sid}",
                        "category": "permits",
                        "badge": "Routed to You",
                        "severity": "urgent" if st == "pending" else "action",
                        "title": _permit_label(pnum, addr, ptype),
                        "detail": f"{step_name}{dept_info} — awaiting your review.",
                        "route": f"#permits-review/{pid}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 3. Clerk / Admin permit queue & feedback
            if can_manage_permits and has_permits:
                cur.execute(
                    """
                    SELECT id, permit_number, property_address, permit_type_name,
                           applicant_name, created_at
                    FROM permits
                    WHERE status = 'submitted'
                    ORDER BY created_at DESC
                    LIMIT 20
                    """
                )
                for pid, pnum, addr, ptype, app_name, created_at in cur.fetchall():
                    who = (app_name or "").strip() or "applicant"
                    items.append({
                        "key": f"permit-submitted-{pid}",
                        "category": "permits",
                        "badge": "New Permit",
                        "severity": "action",
                        "title": _permit_label(pnum, addr, ptype),
                        "detail": f"Submitted by {who} — ready for intake.",
                        "route": f"#permits-review/{pid}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

                if has_msgs:
                    cur.execute(
                        """
                        SELECT DISTINCT ON (pm.permit_id)
                               pm.id, pm.permit_id, p.permit_number, p.property_address,
                               p.permit_type_name, pm.sender_username, pm.sender_role,
                               pm.body, pm.created_at
                        FROM permit_messages pm
                        JOIN permits p ON p.id = pm.permit_id
                        WHERE LOWER(pm.sender_username) <> LOWER(%s)
                          AND pm.created_at > now() - interval '14 days'
                        ORDER BY pm.permit_id, pm.id DESC
                        LIMIT 20
                        """,
                        (username,),
                    )
                    for mid, pid, pnum, addr, ptype, sender, srole, body, created_at in cur.fetchall():
                        role_tag = f" ({srole})" if srole else ""
                        items.append({
                            "key": f"permit-msg-{mid}",
                            "category": "permits",
                            "badge": "Feedback",
                            "severity": "action",
                            "title": _permit_label(pnum, addr, ptype),
                            "detail": f"From @{sender}{role_tag}: {_snippet(body)}",
                            "route": f"#permits-review/{pid}",
                            "created_at": created_at.isoformat() if created_at else "",
                        })

            # 4. Clerk: pending agenda item proposals
            if can_manage_agendas and has_council_subs:
                cur.execute(
                    """
                    SELECT id, title, submitted_username, target_date, created_at
                    FROM council_submissions
                    WHERE status = 'pending'
                    ORDER BY created_at DESC
                    LIMIT 20
                    """
                )
                for sid, stitle, sub_user, target_date, created_at in cur.fetchall():
                    date_txt = f" · target {target_date}" if target_date else ""
                    items.append({
                        "key": f"agenda-proposal-{sid}",
                        "category": "agendas",
                        "badge": "Agenda Proposal",
                        "severity": "urgent",
                        "title": stitle,
                        "detail": f"Proposed by @{sub_user}{date_txt} — awaiting assignment.",
                        "route": "#agendas/queue",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

    visible = [it for it in items if it["key"] not in resolved_keys]
    visible.sort(key=lambda x: (0 if x["severity"] == "urgent" else 1, x["created_at"]), reverse=False)
    # Sort urgent first, then newest first within each severity
    visible.sort(key=lambda x: x["created_at"], reverse=True)
    visible.sort(key=lambda x: 0 if x["severity"] == "urgent" else 1)
    return {"items": visible, "count": len(visible)}


@router.post("/resolve")
def resolve_notification(body: ResolveOneIn, request: Request):
    """Mark a single notification item key as resolved for the current user."""
    user = _require_user(request)
    key = (body.item_key or "").strip()
    if not key or len(key) > 120:
        raise HTTPException(status_code=400, detail="Valid item_key is required")
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_notification_resolutions (user_id, item_key)
                VALUES (%s, %s)
                ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                """,
                (int(user["id"]), key),
            )
        conn.commit()
    return {"ok": True, "item_key": key}


@router.post("/resolve-all")
def resolve_all_notifications(body: ResolveManyIn, request: Request):
    """Mark multiple notification item keys as resolved for the current user."""
    user = _require_user(request)
    keys = [str(k).strip() for k in (body.item_keys or []) if str(k).strip() and len(str(k).strip()) <= 120]
    if not keys:
        return {"ok": True, "resolved": 0}
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for key in keys[:100]:
                cur.execute(
                    """
                    INSERT INTO user_notification_resolutions (user_id, item_key)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                    """,
                    (int(user["id"]), key),
                )
        conn.commit()
    return {"ok": True, "resolved": len(keys[:100])}
