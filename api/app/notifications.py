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

from datetime import datetime, UTC
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .civic_time import city_timezone
from . import auth, integrations
from .db import pool
from .registry import is_feature_enabled, get_enabled_module_ids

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
    from .locks import AdvisoryLock

    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.NOTIFICATIONS_SCHEMA,))
        with conn.cursor() as cur:
            cur.execute(SCHEMA)


class ResolveOneIn(BaseModel):
    item_key: str = Field(..., max_length=120)


class ResolveManyIn(BaseModel):
    item_keys: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=200)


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


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


@router.get("/pending")
def list_pending_notifications(request: Request):  # noqa: C901, PLR0912, PLR0915
    """Return unresolved action items tailored to the signed-in user's role & permissions."""
    user = _require_user(request)
    uid = int(user["id"])
    username = (user.get("username") or "").strip()
    role = (user.get("role") or "").strip()
    is_resident = role in ("applicant", "read_only")
    can_manage_permits = auth.has_permission(user, "permits.manage")
    can_manage_agendas = auth.has_permission(user, "agendas.manage")
    can_manage_complaints = auth.has_permission(user, "complaints.manage")
    can_manage_calendar = auth.has_permission(user, "calendar.manage")
    can_manage_records = auth.has_permission(user, "records.manage")
    can_manage_forms = auth.has_permission(user, "forms.manage")
    can_manage_blog = auth.has_permission(user, "blog.manage")
    can_manage_notices = auth.has_permission(user, "notices.manage")
    can_manage_citations = auth.has_permission(user, "citations.manage")

    enabled_modules = set(get_enabled_module_ids())
    permits_enabled = "permits" in enabled_modules
    agendas_enabled = "agendas" in enabled_modules
    complaints_enabled = "complaints" in enabled_modules
    calendar_enabled = "reservations" in enabled_modules
    records_enabled = "records" in enabled_modules
    communications_enabled = "communications" in enabled_modules
    citations_enabled = "citations" in enabled_modules

    items: list[dict] = []
    with pool.connection() as conn:
        routing = integrations.load_notification_routing(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT item_key FROM user_notification_resolutions "
                "WHERE user_id = %s AND resolved_at >= now() - interval '90 days' "
                "ORDER BY resolved_at DESC, item_key DESC LIMIT %s",
                (uid, _MAX_USER_RESOLUTIONS),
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
            if permits_enabled and has_permits and (is_resident or not can_manage_permits):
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
                        SELECT * FROM (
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
                        ) latest
                        ORDER BY latest.id DESC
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
            if permits_enabled and not is_resident and can_manage_permits and has_steps and has_permits:
                clean_title = user_title.strip()
                title_pattern = f"%{_escape_like(clean_title)}%" if clean_title else ""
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
                          AND (ws.department ILIKE %s ESCAPE '\\' OR ws.step_name ILIKE %s ESCAPE '\\')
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
            if permits_enabled and not is_resident and has_permits:
                if integrations.should_show_gavel_event(routing, "permits_submitted", uid, can_manage_permits):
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

                if integrations.should_show_gavel_event(routing, "permits_updated", uid, can_manage_permits):
                    cur.execute(
                        """
                        SELECT id, permit_number, property_address, permit_type_name, updated_at
                        FROM permits
                        WHERE as_built_status = 'under_review'
                        ORDER BY updated_at DESC
                        LIMIT 20
                        """
                    )
                    for pid, pnum, addr, ptype, updated_at in cur.fetchall():
                        items.append({
                            "key": f"permit-as-built-{pid}",
                            "category": "permits",
                            "badge": "As-Built Review",
                            "severity": "urgent",
                            "title": _permit_label(pnum, addr, ptype),
                            "detail": "As-Built drawing submitted — awaiting sign-off before closing.",
                            "route": f"#permits-review/{pid}",
                            "created_at": updated_at.isoformat() if updated_at else "",
                        })

                if has_msgs and integrations.should_show_gavel_event(routing, "permits_updated", uid, can_manage_permits):
                    cur.execute(
                        """
                        SELECT * FROM (
                        SELECT DISTINCT ON (pm.permit_id)
                               pm.id, pm.permit_id, p.permit_number, p.property_address,
                               p.permit_type_name, pm.sender_username, pm.sender_role,
                               pm.body, pm.created_at
                        FROM permit_messages pm
                        JOIN permits p ON p.id = pm.permit_id
                        WHERE LOWER(pm.sender_username) <> LOWER(%s)
                          AND pm.created_at > now() - interval '14 days'
                        ORDER BY pm.permit_id, pm.id DESC
                        ) latest
                        ORDER BY latest.id DESC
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

            # 4. Clerk: pending agenda item proposals, public comments & speaker sign-ups
            if agendas_enabled and not is_resident and has_council_subs and is_feature_enabled("agendas", "council_submissions") and integrations.should_show_gavel_event(routing, "agendas_council_submission", uid, can_manage_agendas):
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

            if agendas_enabled and not is_resident and _table_exists(cur, "agenda_public_comments") and integrations.should_show_gavel_event(routing, "agendas_public_comment", uid, can_manage_agendas):
                cur.execute(
                    """
                    SELECT c.id, c.agenda_id, a.title, c.author_name, c.body, c.created_at
                    FROM agenda_public_comments c
                    JOIN agendas a ON a.id = c.agenda_id
                    WHERE c.created_at > now() - interval '14 days'
                    ORDER BY c.id DESC
                    LIMIT 20
                    """
                )
                for cid, aid, atitle, author, body, created_at in cur.fetchall():
                    items.append({
                        "key": f"agenda-comment-{cid}",
                        "category": "agendas",
                        "badge": "Public Comment",
                        "severity": "action",
                        "title": atitle or f"Agenda #{aid}",
                        "detail": f"From {author}: {_snippet(body)}",
                        "route": f"#agendas/{aid}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            if agendas_enabled and not is_resident and _table_exists(cur, "agenda_speakers") and integrations.should_show_gavel_event(routing, "agendas_speaker_signup", uid, can_manage_agendas):
                cur.execute(
                    """
                    SELECT s.id, s.agenda_id, a.title, s.speaker_name, s.stance, s.topic_note, s.created_at
                    FROM agenda_speakers s
                    JOIN agendas a ON a.id = s.agenda_id
                    WHERE s.status = 'waiting'
                    ORDER BY s.id DESC
                    LIMIT 20
                    """
                )
                for sid, aid, atitle, sname, stance, topic, created_at in cur.fetchall():
                    items.append({
                        "key": f"agenda-speaker-{sid}",
                        "category": "agendas",
                        "badge": "Speaker Sign-Up",
                        "severity": "action",
                        "title": f"{sname} · {atitle or f'Agenda #{aid}'}",
                        "detail": f"Stance: {stance}" + (f" — {_snippet(topic)}" if topic else ""),
                        "route": f"#agendas/{aid}/live",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 5. Complaints & 311 / Public Works Orders
            if complaints_enabled and not is_resident and _table_exists(cur, "complaints") and integrations.should_show_gavel_event(routing, "complaints_submitted", uid, can_manage_complaints):
                can_view_private_complaints = auth.has_permission(user, "complaints.view_private")
                cur.execute(
                    """
                    SELECT id, complaint_number, subject_property_address, conduct_description,
                           complainant_name, is_anonymous, created_at
                    FROM complaints
                    WHERE status = 'submitted'
                    ORDER BY id DESC
                    LIMIT 20
                    """
                )
                for cid, cnum, addr, desc, cname, is_anon, created_at in cur.fetchall():
                    title = f"{cnum} · {addr}" if (addr or "").strip() else cnum
                    who = ((cname or "").strip() or "a resident") if (can_view_private_complaints and not is_anon) else "a resident"
                    items.append({
                        "key": f"complaint-{cid}",
                        "category": "complaints",
                        "badge": "New Complaint",
                        "severity": "action",
                        "title": title,
                        "detail": f"Filed by {who}: {_snippet(desc)}",
                        "route": f"#complaints-manage/{cid}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            if complaints_enabled and not is_resident and _table_exists(cur, "public_works_orders") and is_feature_enabled("complaints", "work_orders") and integrations.should_show_gavel_event(routing, "complaints_work_order", uid, can_manage_complaints):
                cur.execute(
                    """
                    SELECT id, work_order_number, category, location, description, priority, created_at
                    FROM public_works_orders
                    WHERE status = 'open'
                    ORDER BY id DESC
                    LIMIT 20
                    """
                )
                for woid, wonum, cat, loc, desc, prio, created_at in cur.fetchall():
                    title = f"{wonum} · {cat}" + (f" ({loc})" if (loc or "").strip() else "")
                    items.append({
                        "key": f"work-order-{woid}",
                        "category": "complaints",
                        "badge": "311 / Work Order",
                        "severity": "urgent" if prio in ("urgent", "high", "emergency") else "action",
                        "title": title,
                        "detail": _snippet(desc),
                        "route": "#complaints-manage/work_orders",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 6. Calendar: facility reservations & program registrations
            if calendar_enabled and not is_resident and _table_exists(cur, "facility_reservations") and is_feature_enabled("reservations", "reservations") and integrations.should_show_gavel_event(routing, "calendar_reservation_requested", uid, can_manage_calendar):
                cur.execute(
                    """
                    SELECT id, reservation_number, facility_name, event_date, requester_name, event_title, created_at
                    FROM facility_reservations
                    WHERE status = 'pending'
                    ORDER BY id DESC
                    LIMIT 20
                    """
                )
                for rid, rnum, fname, ev_date, req_name, ev_title, created_at in cur.fetchall():
                    date_str = ev_date.isoformat() if ev_date else ""
                    items.append({
                        "key": f"reservation-{rid}",
                        "category": "calendar",
                        "badge": "Reservation",
                        "severity": "action",
                        "title": f"{rnum} · {fname or 'Facility'} ({date_str})",
                        "detail": f"Requested by {req_name}" + (f" for {ev_title}" if ev_title else ""),
                        "route": "#calendar-manage/reservations",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            if calendar_enabled and not is_resident and _table_exists(cur, "program_registrations") and integrations.should_show_gavel_event(routing, "calendar_program_registration", uid, can_manage_calendar):
                cur.execute(
                    """
                    SELECT r.id, r.registration_number, p.title, r.participant_name, r.status, r.created_at
                    FROM program_registrations r
                    JOIN recreation_programs p ON p.id = r.program_id
                    WHERE r.created_at > now() - interval '14 days'
                    ORDER BY r.id DESC
                    LIMIT 20
                    """
                )
                for reg_id, reg_num, ptitle, pname, st, created_at in cur.fetchall():
                    items.append({
                        "key": f"program-reg-{reg_id}",
                        "category": "calendar",
                        "badge": "Program Reg",
                        "severity": "action",
                        "title": f"{reg_num} · {ptitle}",
                        "detail": f"{pname} ({st})",
                        "route": "#calendar-manage/programs",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 7. Records / FOIA requests
            if records_enabled and not is_resident and _table_exists(cur, "public_records_requests") and is_feature_enabled("records", "foia_requests") and integrations.should_show_gavel_event(routing, "records_foia", uid, can_manage_records):
                cur.execute(
                    """
                    SELECT id, request_number, subject, requester_name, created_at
                    FROM public_records_requests
                    WHERE status = 'submitted'
                    ORDER BY id DESC
                    LIMIT 20
                    """
                )
                for req_id, req_num, subj, req_name, created_at in cur.fetchall():
                    items.append({
                        "key": f"foia-{req_id}",
                        "category": "records",
                        "badge": "FOIA Request",
                        "severity": "urgent",
                        "title": f"{req_num} · {_snippet(subj, 60)}",
                        "detail": f"Submitted by {req_name} — awaiting review.",
                        "route": "#records-repo/foia",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 8. Custom Forms & Polls submissions
            if communications_enabled and not is_resident and _table_exists(cur, "city_form_submissions") and integrations.should_show_gavel_event(routing, "forms_submitted", uid, can_manage_forms):
                cur.execute(
                    """
                    SELECT s.id, s.form_id, f.title, s.submitter_name, s.submitter_email, s.created_at
                    FROM city_form_submissions s
                    JOIN city_forms f ON f.id = s.form_id
                    WHERE s.status = 'new'
                    ORDER BY s.id DESC
                    LIMIT 20
                    """
                )
                for sub_id, fid, ftitle, sname, semail, created_at in cur.fetchall():
                    who = (sname or "").strip() or (semail or "").strip() or "resident"
                    items.append({
                        "key": f"form-sub-{sub_id}",
                        "category": "forms",
                        "badge": "Form Submission",
                        "severity": "action",
                        "title": ftitle,
                        "detail": f"Submitted by {who} — ready for review.",
                        "route": f"#forms-manage/{fid}/submissions",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 9. Blog comments awaiting moderation
            if communications_enabled and not is_resident and _table_exists(cur, "blog_comments") and integrations.should_show_gavel_event(routing, "blog_comment_pending", uid, can_manage_blog):
                cur.execute(
                    """
                    SELECT c.id, p.title, c.author_name, c.body, c.created_at
                    FROM blog_comments c
                    JOIN blog_posts p ON p.id = c.post_id
                    WHERE c.status = 'pending'
                    ORDER BY c.id DESC
                    LIMIT 20
                    """
                )
                for cid, ptitle, author, body, created_at in cur.fetchall():
                    items.append({
                        "key": f"blog-comment-{cid}",
                        "category": "blog",
                        "badge": "Blog Comment",
                        "severity": "action",
                        "title": ptitle,
                        "detail": f"From {author}: {_snippet(body)}",
                        "route": "#blog-manage/comments",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 10. Notices / Bids / Jobs public responses
            if communications_enabled and not is_resident and _table_exists(cur, "city_notice_responses") and integrations.should_show_gavel_event(routing, "notices_responses", uid, can_manage_notices):
                cur.execute(
                    """
                    SELECT r.id, r.notice_id, n.title, r.response_type, r.applicant_name, r.created_at
                    FROM city_notice_responses r
                    JOIN city_notices n ON n.id = r.notice_id
                    WHERE r.created_at > now() - interval '14 days'
                    ORDER BY r.id DESC
                    LIMIT 20
                    """
                )
                for rid, nid, ntitle, rtype, aname, created_at in cur.fetchall():
                    kind = "Job Application" if rtype == "job_application" else "Bid Plan-Holder"
                    items.append({
                        "key": f"notice-resp-{rid}",
                        "category": "notices",
                        "badge": kind,
                        "severity": "action",
                        "title": ntitle,
                        "detail": f"Submitted by {aname}.",
                        "route": f"#notices-manage/{nid}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            # 11. Contested citations
            if citations_enabled and not is_resident and _table_exists(cur, "municipal_bills") and integrations.should_show_gavel_event(routing, "citations_contested", uid, can_manage_citations):
                cur.execute(
                    """
                    SELECT id, reference_number, description, dispute_notes, updated_at
                    FROM municipal_bills
                    WHERE bill_type = 'citation'
                      AND dispute_status = 'contested'
                      AND payment_status = 'unpaid'
                    ORDER BY updated_at DESC
                    LIMIT 20
                    """
                )
                for bid, ref_num, bdesc, notes, updated_at in cur.fetchall():
                    items.append({
                        "key": f"citation-contested-{bid}",
                        "category": "citations",
                        "badge": "Citation Contested",
                        "severity": "urgent",
                        "title": f"{ref_num} · {_snippet(bdesc, 50)}" if (bdesc or "").strip() else ref_num,
                        "detail": _snippet(notes) or "Contested online — hearing/review requested.",
                        "route": "#citations-manage",
                        "created_at": updated_at.isoformat() if updated_at else "",
                    })

            # 12. Online payments that were captured but could not be credited
            if not is_resident and _table_exists(cur, "unapplied_payments"):
                from .payments.bills import _allowed_bill_types, bill_ledger_route

                bill_types = sorted(_allowed_bill_types(user))
                cur.execute(
                    "SELECT id, reference_number, item_type, bill_type, amount_cents, reason, created_at "
                    "FROM unapplied_payments WHERE status = 'open' "
                    "AND (%s OR (item_type = 'bill' AND bill_type = ANY(%s))) ORDER BY id LIMIT 20",
                    (auth.has_permission(user, "settings.manage"), bill_types),
                )
                for pid, ref_num, itype, btype, cents, reason, created_at in cur.fetchall():
                    items.append({
                        "key": f"payment-unapplied-{pid}",
                        "category": "billing",
                        "badge": "Payment Not Credited",
                        "severity": "urgent",
                        "title": f"${cents / 100:,.2f} · {ref_num or itype.replace('_', ' ')}",
                        "detail": _snippet(reason) or "Apply this payment to a bill or refund it in Stripe.",
                        "route": f"#{bill_ledger_route(btype)}",
                        "created_at": created_at.isoformat() if created_at else "",
                    })

            if auth.has_permission(user, "settings.manage") or auth.has_permission(user, "agendas.manage"):
                if _table_exists(cur, "accessible_html_companions"):
                    cur.execute(
                        """
                        SELECT source_type, source_id, title, updated_at
                        FROM accessible_html_companions
                        WHERE status = 'stale'
                        ORDER BY updated_at DESC
                        LIMIT 25
                        """
                    )
                    for st, sid, title, updated_at in cur.fetchall():
                        items.append({
                            "key": f"pdf-stale-{st}-{sid}",
                            "category": "accessibility",
                            "badge": "Stale companion",
                            "severity": "urgent",
                            "title": _snippet(title, 64) or f"{st} #{sid}",
                            "detail": "Source PDF was updated — re-review and re-approve its Accessible HTML companion.",
                            "route": "#pdf-accessibility",
                            "created_at": updated_at.isoformat() if updated_at else "",
                        })

                if _table_exists(cur, "pdf_remediation_requests"):
                    cur.execute(
                        """
                        SELECT id, document_title, requester_name, due_at, status, created_at
                        FROM pdf_remediation_requests
                        WHERE status IN ('open', 'in_progress')
                        ORDER BY due_at ASC NULLS LAST, created_at DESC
                        LIMIT 25
                        """
                    )
                    requests = cur.fetchall()
                    tz = city_timezone(cur)
                    for req_id, doc_title, req_name, due_at, req_status, created_at in requests:
                        is_overdue = bool(due_at and due_at < datetime.now(UTC))
                        who = f" from {req_name}" if (req_name or "").strip() else ""
                        due_txt = f" (due {due_at.astimezone(tz).date().isoformat()})" if due_at else ""
                        items.append({
                            "key": f"pdf-req-{req_id}",
                            "category": "accessibility",
                            "badge": "Overdue a11y request" if is_overdue else "Accessibility request",
                            "severity": "urgent" if is_overdue else "normal",
                            "title": _snippet(doc_title, 64) or f"Request #{req_id}",
                            "detail": f"Requested{who}{due_txt} · status: {req_status}",
                            "route": "#pdf-accessibility?tab=requests",
                            "created_at": created_at.isoformat() if created_at else "",
                        })

    visible = [it for it in items if it["key"] not in resolved_keys]
    visible.sort(key=lambda x: (0 if x["severity"] == "urgent" else 1, x["created_at"]), reverse=False)
    # Sort urgent first, then newest first within each severity
    visible.sort(key=lambda x: x["created_at"], reverse=True)
    visible.sort(key=lambda x: 0 if x["severity"] == "urgent" else 1)
    return {"items": visible, "count": len(visible)}


_MAX_USER_RESOLUTIONS = 1000
_VALID_NOTIFICATION_KEY_PREFIXES = (
    "permit-pay-",
    "permit-info-",
    "permit-status-",
    "permit-res-msg-",
    "permit-step-",
    "permit-submitted-",
    "permit-as-built-",
    "permit-msg-",
    "agenda-proposal-",
    "agenda-comment-",
    "agenda-speaker-",
    "complaint-",
    "work-order-",
    "reservation-",
    "program-reg-",
    "foia-",
    "form-sub-",
    "blog-comment-",
    "notice-resp-",
    "citation-contested-",
    "pdf-stale-",
    "pdf-req-",
)
_NOTIFICATION_KEY_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


def _is_valid_notification_key(key: str) -> bool:
    return bool(_NOTIFICATION_KEY_RE.fullmatch(key or "") and key.startswith(_VALID_NOTIFICATION_KEY_PREFIXES))


def _prune_user_resolutions(cur, uid: int) -> None:
    cur.execute(
        "DELETE FROM user_notification_resolutions "
        "WHERE user_id = %s AND ("
        "  resolved_at < now() - interval '90 days' "
        "  OR item_key NOT IN ("
        "    SELECT item_key FROM user_notification_resolutions "
        "    WHERE user_id = %s ORDER BY resolved_at DESC, item_key DESC LIMIT %s"
        "  )"
        ")",
        (uid, uid, _MAX_USER_RESOLUTIONS),
    )


@router.post("/resolve")
def resolve_notification(body: ResolveOneIn, request: Request):
    """Mark a single notification item key as resolved for the current user."""
    user = _require_user(request)
    key = (body.item_key or "").strip()
    if not _is_valid_notification_key(key):
        raise HTTPException(status_code=400, detail="Valid item_key is required")
    uid = int(user["id"])
    if uid <= 0 or user.get("is_platform_support"):
        return {"ok": True, "item_key": key}
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_notification_resolutions (user_id, item_key)
                VALUES (%s, %s)
                ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                """,
                (uid, key),
            )
            _prune_user_resolutions(cur, uid)
        conn.commit()
    return {"ok": True, "item_key": key}


@router.post("/resolve-all")
def resolve_all_notifications(body: ResolveManyIn, request: Request):
    """Mark multiple notification item keys as resolved for the current user."""
    user = _require_user(request)
    # The request model refuses more than 200 keys, so everything accepted is processed.
    keys = list(dict.fromkeys(str(k).strip() for k in (body.item_keys or []) if str(k).strip()))
    if not keys:
        return {"ok": True, "resolved": 0}
    if any(not _is_valid_notification_key(k) for k in keys):
        raise HTTPException(status_code=400, detail="Invalid item_key in item_keys")
    uid = int(user["id"])
    if uid <= 0 or user.get("is_platform_support"):
        return {"ok": True, "resolved": len(keys)}
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for key in keys:
                cur.execute(
                    """
                    INSERT INTO user_notification_resolutions (user_id, item_key)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
                    """,
                    (uid, key),
                )
            _prune_user_resolutions(cur, uid)
        conn.commit()
    return {"ok": True, "resolved": len(keys)}
