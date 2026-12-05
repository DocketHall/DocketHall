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

"""Extended AI Assistant tool declarations and handlers covering all DocketHall modules."""
from __future__ import annotations

from psycopg import sql

def execute_admin_ext_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    if name == "delete_calendar_event":
        eid = int(args["event_id"])
        row = conn.execute("DELETE FROM calendar_events WHERE id = %s RETURNING title", (eid,)).fetchone()
        if not row:
            return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
        return (
            {"ok": True, "deleted_event_id": eid},
            {"tool": name, "summary": f"Deleted calendar event '{row[0]}'", "route": "/app/calendar-manage"},
        )

    if name == "decide_facility_reservation":
        from ..calendar_mod import RESERVATION_STATUSES, _find_reservation_conflict
        rid = int(args["reservation_id"])
        st = str(args["status"]).strip().lower()
        st = {"denied": "declined"}.get(st, st)
        if st not in RESERVATION_STATUSES:
            return {"ok": False, "error": f"Invalid status '{st}'. Must be one of: {', '.join(RESERVATION_STATUSES)}"}, None
        notes = str(args.get("staff_notes") or "").strip()
        cur = conn.execute(
            "SELECT facility_id, facility_name, event_date, rental_mode, start_time, end_time "
            "FROM facility_reservations WHERE id = %s",
            (rid,),
        ).fetchone()
        if not cur:
            return {"ok": False, "error": f"Reservation #{rid} not found"}, None
        if st == "approved":
            conflict = _find_reservation_conflict(
                conn, cur[0], cur[2], cur[3], cur[4], cur[5], exclude_id=rid
            )
            if conflict:
                return {"ok": False, "error": f"Cannot approve: {cur[1]} {conflict[1]}"}, None
        row = conn.execute(
            "UPDATE facility_reservations SET status = %s, staff_notes = COALESCE(NULLIF(%s, ''), staff_notes), reviewed_by = %s, updated_at = now() "
            "WHERE id = %s RETURNING id, reservation_number, status",
            (st, notes, username, rid),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Reservation #{rid} not found"}, None
        return (
            {"ok": True, "reservation_id": row[0], "reservation_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Set reservation {row[1]} to {row[2]}", "route": "/app/calendar-manage"},
        )

    if name == "update_directory_entry":
        eid = args.get("entry_id")
        nmatch = str(args.get("name_match") or "").strip()
        where = sql.SQL("id = %s") if eid is not None else sql.SQL("LOWER(trim(name)) = LOWER(%s)")
        key_val = int(eid) if eid is not None else nmatch
        sets: list[sql.Composable] = []
        params: list = []
        for k in ("title_role", "department", "email", "phone", "office_hours"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("is_public") is not None:
            sets.append(sql.SQL("is_public = %s"))
            params.append(bool(args["is_public"]))
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(key_val)
        row = conn.execute(
            sql.SQL("UPDATE city_directory_entries SET {} WHERE {} RETURNING id, name").format(
                sql.SQL(", ").join(sets), where
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Directory contact not found"}, None
        return (
            {"ok": True, "entry_id": row[0], "name": row[1]},
            {"tool": name, "summary": f"Updated directory contact '{row[1]}'", "route": "/app/directory-manage"},
        )

    if name == "list_faqs":
        from ..auth import has_permission
        lim = max(1, min(int(args.get("limit") or 15), 30))
        q = str(args.get("search") or "").strip()
        is_mgr = has_permission(user, "directory.manage")
        if q:
            where = (
                sql.SQL("(question ILIKE %s OR answer ILIKE %s)")
                if is_mgr
                else sql.SQL("(question ILIKE %s OR answer ILIKE %s) AND is_public = TRUE")
            )
            rows = conn.execute(
                sql.SQL("SELECT id, question, answer, category, is_public FROM city_faqs WHERE {} ORDER BY sort_order ASC, id ASC LIMIT %s").format(where),
                (f"%{q}%", f"%{q}%", lim),
            ).fetchall()
        else:
            where = sql.SQL("") if is_mgr else sql.SQL("WHERE is_public = TRUE ")
            rows = conn.execute(
                sql.SQL("SELECT id, question, answer, category, is_public FROM city_faqs {}ORDER BY sort_order ASC, id ASC LIMIT %s").format(where),
                (lim,),
            ).fetchall()
        return (
            {"ok": True, "faqs": [{"id": r[0], "question": r[1], "answer": r[2], "category": r[3], "is_public": r[4]} for r in rows]},
            None,
        )

    if name == "update_faq":
        fid = int(args["faq_id"])
        sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
        params = []
        for k in ("question", "answer", "category"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("is_public") is not None:
            sets.append(sql.SQL("is_public = %s"))
            params.append(bool(args["is_public"]))
        params.append(fid)
        row = conn.execute(
            sql.SQL("UPDATE city_faqs SET {} WHERE id = %s RETURNING id, question").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"FAQ #{fid} not found"}, None
        return (
            {"ok": True, "faq_id": row[0], "question": row[1]},
            {"tool": name, "summary": f"Updated FAQ #{row[0]}", "route": "/app/directory-manage"},
        )

    if name == "list_form_submissions":
        fid = int(args["form_id"])
        lim = max(1, min(int(args.get("limit") or 15), 30))
        rows = conn.execute(
            "SELECT id, submitter_name, submitter_email, responses, status, created_at FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s",
            (fid, lim),
        ).fetchall()
        return (
            {"ok": True, "submissions": [{"id": r[0], "submitter_name": r[1], "submitter_email": r[2], "responses": r[3], "status": r[4], "created_at": r[5].isoformat() if r[5] else None} for r in rows]},
            None,
        )

    if name == "update_form":
        import json
        from ..forms import _clean_fields, _parse_optional_date
        fid = args.get("form_id")
        fslug = str(args.get("slug") or "").strip()
        if fid is None and not fslug:
            return {"ok": False, "error": "Provide form_id or slug"}, None
        sets = [sql.SQL("updated_at = now()")]
        params = []
        for k in ("title", "description", "forward_emails"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("fields") is not None:
            cleaned = _clean_fields(list(args["fields"]))
            sets.append(sql.SQL("fields = %s::jsonb"))
            params.append(json.dumps(cleaned))
        for k in ("allow_anonymous", "is_public"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(bool(args[k]))
        if args.get("closes_at") is not None:
            raw_c = str(args["closes_at"]).strip()
            sets.append(sql.SQL("closes_at = %s"))
            params.append(_parse_optional_date(raw_c) if raw_c else None)
        if fid is not None:
            where = sql.SQL("id = %s")
            params.append(int(fid))
        else:
            where = sql.SQL("slug = %s")
            params.append(fslug)
        row = conn.execute(
            sql.SQL("UPDATE city_forms SET {} WHERE {} RETURNING id, slug, title").format(
                sql.SQL(", ").join(sets), where
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Form not found"}, None
        return (
            {"ok": True, "form_id": row[0], "slug": row[1], "title": row[2]},
            {"tool": name, "summary": f"Updated form '{row[2]}' (#{row[0]})", "route": "/app/forms-manage"},
        )

    if name == "record_bill_payment":
        ref = str(args["reference_number"]).strip()
        amt = str(args["amount_paid"]).strip().lstrip("$")
        method = str(args.get("payment_method") or "check").strip().lower()
        pref = str(args.get("payment_ref") or "").strip()
        notes = str(args.get("notes") or "").strip()
        row = conn.execute(
            "UPDATE municipal_bills SET payment_status = 'paid', amount_paid = %s, payment_method = %s, payment_ref = %s, "
            "paid_at = now(), notes = COALESCE(NULLIF(%s, ''), notes), updated_at = now() "
            "WHERE reference_number = %s RETURNING id, reference_number, bill_type, payer_name",
            (amt, method, pref, notes, ref),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        route = "/app/utilities-manage" if row[2] == "utility" else "/app/billing-manage"
        return (
            {"ok": True, "bill_id": row[0], "reference_number": row[1], "payment_status": "paid", "amount_paid": amt},
            {"tool": name, "summary": f"Recorded ${amt} payment on {row[1]} ({row[3]})", "route": route},
        )

    if name == "update_bill":
        ref = str(args["reference_number"]).strip()
        sets = [sql.SQL("updated_at = now()")]
        params = []
        for k in ("amount_due", "dispute_status", "notes"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip().lstrip("$") if k == "amount_due" else str(args[k]).strip())
        if args.get("due_date"):
            sets.append(sql.SQL("due_date = %s"))
            params.append(str(args["due_date"]).strip())
        params.append(ref)
        row = conn.execute(
            sql.SQL("UPDATE municipal_bills SET {} WHERE reference_number = %s RETURNING id, reference_number, bill_type").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        route = "/app/utilities-manage" if row[2] == "utility" else "/app/billing-manage"
        return (
            {"ok": True, "bill_id": row[0], "reference_number": row[1]},
            {"tool": name, "summary": f"Updated {row[1]}", "route": route},
        )

    if name == "list_users":
        lim = max(1, min(int(args.get("limit") or 25), 50))
        rows = conn.execute(
            "SELECT id, username, role, email, is_active FROM users ORDER BY id ASC LIMIT %s",
            (lim,),
        ).fetchall()
        return (
            {"ok": True, "users": [{"id": r[0], "username": r[1], "role": r[2], "email": r[3], "is_active": r[4]} for r in rows]},
            None,
        )

    if name == "update_user_role":
        uname = str(args["username"]).strip()
        sets = []
        params = []
        if args.get("role"):
            sets.append(sql.SQL("role = %s"))
            params.append(str(args["role"]).strip())
        if args.get("is_active") is not None:
            sets.append(sql.SQL("is_active = %s"))
            params.append(bool(args["is_active"]))
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(uname)
        row = conn.execute(
            sql.SQL("UPDATE users SET {} WHERE username = %s RETURNING id, username, role, is_active").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"User '{uname}' not found"}, None
        return (
            {"ok": True, "user_id": row[0], "username": row[1], "role": row[2], "is_active": row[3]},
            {"tool": name, "summary": f"Updated user '{row[1]}' ({row[2]})", "route": "/app/users"},
        )

    if name == "list_audit_log":
        lim = max(1, min(int(args.get("limit") or 20), 50))
        q = str(args.get("action_filter") or "").strip()
        if q:
            rows = conn.execute(
                "SELECT id, actor_username, action, target_type, summary, created_at FROM core_audit_log WHERE action ILIKE %s OR summary ILIKE %s ORDER BY id DESC LIMIT %s",
                (f"%{q}%", f"%{q}%", lim),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, actor_username, action, target_type, summary, created_at FROM core_audit_log ORDER BY id DESC LIMIT %s",
                (lim,),
            ).fetchall()
        return (
            {"ok": True, "audit_log": [{"id": r[0], "actor": r[1], "action": r[2], "target_type": r[3], "summary": r[4], "created_at": r[5].isoformat() if r[5] else None} for r in rows]},
            None,
        )

    return None

    return None
