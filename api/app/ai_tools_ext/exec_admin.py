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
        from ..audit import record_audit
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "Deleting calendar events is disabled in demo mode"}, None
        eid = int(args["event_id"])
        row = conn.execute("DELETE FROM calendar_events WHERE id = %s RETURNING title", (eid,)).fetchone()
        if not row:
            return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
        record_audit(username, "calendar.event_deleted", "calendar_events", eid, f"Deleted calendar event '{row[0]}' via AI assistant", conn=conn)
        return (
            {"ok": True, "deleted_event_id": eid},
            {"tool": name, "summary": f"Deleted calendar event '{row[0]}'", "route": "/app/calendar-manage"},
        )

    if name == "decide_facility_reservation":
        from ..audit import record_audit
        from ..calendar_mod import RESERVATION_STATUSES, _find_reservation_conflict
        rid = int(args["reservation_id"])
        st = str(args["status"]).strip().lower()
        st = {"denied": "declined"}.get(st, st)
        if st not in RESERVATION_STATUSES:
            return {"ok": False, "error": f"Invalid status '{st}'. Must be one of: {', '.join(RESERVATION_STATUSES)}"}, None
        notes = str(args.get("staff_notes") or "").strip()
        # Lock parent reservable_facilities before child facility_reservations to match calendar_mod.update_reservation.
        fac_lookup = conn.execute(
            "SELECT facility_id FROM facility_reservations WHERE id = %s",
            (rid,),
        ).fetchone()
        if not fac_lookup:
            return {"ok": False, "error": f"Reservation #{rid} not found"}, None
        if st == "approved":
            conn.execute(
                "SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE",
                (fac_lookup[0],),
            ).fetchone()
        cur = conn.execute(
            "SELECT facility_id, facility_name, event_date, rental_mode, start_time, end_time "
            "FROM facility_reservations WHERE id = %s FOR UPDATE",
            (rid,),
        ).fetchone()
        if not cur:
            return {"ok": False, "error": f"Reservation #{rid} not found"}, None
        if st == "approved":
            if cur[0] != fac_lookup[0]:
                conn.execute(
                    "SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE",
                    (cur[0],),
                ).fetchone()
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
        record_audit(username, "reservation.updated", "facility_reservations", row[0], f"Set reservation {row[1]} to {row[2]} via AI assistant", conn=conn)
        return (
            {"ok": True, "reservation_id": row[0], "reservation_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Set reservation {row[1]} to {row[2]}", "route": "/app/calendar-manage"},
        )

    if name == "update_directory_entry":
        from ..audit import record_audit
        from ..blog_utils import validate_optional_email
        eid = args.get("entry_id")
        nmatch = str(args.get("name_match") or "").strip()
        where = sql.SQL("id = %s") if eid is not None else sql.SQL("LOWER(trim(name)) = LOWER(%s)")
        key_val = int(eid) if eid is not None else nmatch
        sets: list[sql.Composable] = []
        params: list = []
        if args.get("email") is not None:
            try:
                clean_email = validate_optional_email(str(args["email"]))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}, None
            sets.append(sql.SQL("email = %s"))
            params.append(clean_email)
        for k in ("title_role", "department", "phone", "office_hours"):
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
        record_audit(username, "directory.updated", "city_directory_entries", row[0], f"Updated directory contact '{row[1]}' via AI assistant", conn=conn)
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
        from ..audit import record_audit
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
        record_audit(username, "faq.updated", "city_faqs", row[0], f"Updated FAQ #{row[0]} via AI assistant", conn=conn)
        return (
            {"ok": True, "faq_id": row[0], "question": row[1]},
            {"tool": name, "summary": f"Updated FAQ #{row[0]}", "route": "/app/directory-manage"},
        )

    if name == "list_form_submissions":
        import json
        from ..ai_assistant.tool_helpers import _wrap_untrusted
        fid = int(args["form_id"])
        lim = max(1, min(int(args.get("limit") or 15), 30))
        rows = conn.execute(
            "SELECT id, submitter_name, submitter_email, responses, status, created_at FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s",
            (fid, lim),
        ).fetchall()
        return (
            {"ok": True, "submissions": [{"id": r[0], "submitter_name": _wrap_untrusted(r[1]), "submitter_email": _wrap_untrusted(r[2]), "responses": _wrap_untrusted(json.dumps(r[3])) if r[3] is not None else "", "status": r[4], "created_at": r[5].isoformat() if r[5] else None} for r in rows]},
            None,
        )

    if name == "update_form":
        import json
        from ..audit import record_audit
        from ..forms import _clean_fields, _parse_optional_date, normalize_forward_emails
        fid = args.get("form_id")
        fslug = str(args.get("slug") or "").strip()
        if fid is None and not fslug:
            return {"ok": False, "error": "Provide form_id or slug"}, None
        sets = [sql.SQL("updated_at = now()")]
        params = []
        for k in ("title", "description"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("forward_emails") is not None:
            try:
                clean_fwd = normalize_forward_emails(str(args["forward_emails"]))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}, None
            sets.append(sql.SQL("forward_emails = %s"))
            params.append(clean_fwd)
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
        record_audit(username, "form.updated", "city_forms", row[0], f"Updated form '{row[2]}' via AI assistant", conn=conn)
        return (
            {"ok": True, "form_id": row[0], "slug": row[1], "title": row[2]},
            {"tool": name, "summary": f"Updated form '{row[2]}' (#{row[0]})", "route": "/app/forms-manage"},
        )

    if name == "record_bill_payment":
        import math
        from fastapi import HTTPException
        from ..auth import has_permission
        from ..payments.bills import apply_bill_payment
        from ..registry import is_module_enabled
        ref = str(args["reference_number"]).strip()
        existing = conn.execute(
            "SELECT id, bill_type FROM municipal_bills WHERE reference_number = %s",
            (ref,),
        ).fetchone()
        if not existing:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        if existing[1] == "utility" and not is_module_enabled("utilities"):
            return {"ok": False, "error": "The 'utilities' module is currently disabled."}, None
        if existing[1] == "citation" and not is_module_enabled("citations"):
            return {"ok": False, "error": "The 'citations' module is currently disabled."}, None
        req_perm = "utilities.manage" if existing[1] == "utility" else ("citations.manage" if existing[1] == "citation" else "settings.manage")
        if not (has_permission(user, "settings.manage") or has_permission(user, req_perm)):
            return {"ok": False, "error": f"Insufficient permissions to record payment on {existing[1]} bill {ref}"}, None
        raw_amt = str(args["amount_paid"]).strip().lstrip("$").replace(",", "")
        try:
            amt_val = float(raw_amt)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid amount_paid: must be a numeric amount"}, None
        if not math.isfinite(amt_val) or amt_val <= 0 or amt_val > 1_000_000.0:
            return {"ok": False, "error": "amount_paid must be a finite value between $0.01 and $1,000,000"}, None
        pay_cents = int(round(amt_val * 100))
        if pay_cents <= 0:
            return {"ok": False, "error": "amount_paid must be a finite value between $0.01 and $1,000,000"}, None
        amt = f"{pay_cents / 100:.2f}"
        method = str(args.get("payment_method") or "check").strip().lower()
        valid_methods = ("cash", "check", "card", "ach", "stripe", "online", "money_order", "other")
        if method not in valid_methods:
            return {"ok": False, "error": f"Invalid payment_method '{method}'. Must be one of: {', '.join(valid_methods)}"}, None
        pref = str(args.get("payment_ref") or "").strip()
        notes = str(args.get("notes") or "").strip()
        try:
            row = apply_bill_payment(conn, existing[0], pay_cents, method, pref, username, notes=notes)
        except HTTPException as exc:
            return {"ok": False, "error": str(exc.detail)}, None
        if not row:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        route = "/app/utilities-manage" if row[2] == "utility" else "/app/billing-manage"
        return (
            {"ok": True, "bill_id": row[0], "reference_number": row[1], "payment_status": row[10], "amount_paid": row[19]},
            {"tool": name, "summary": f"Recorded ${amt} payment on {row[1]} ({row[4]})", "route": route},
        )

    if name == "update_bill":
        from datetime import date
        import math
        from ..audit import record_audit
        from ..auth import has_permission
        from ..registry import is_module_enabled
        ref = str(args["reference_number"]).strip()
        existing = conn.execute(
            "SELECT id, bill_type, payment_status FROM municipal_bills WHERE reference_number = %s FOR UPDATE",
            (ref,),
        ).fetchone()
        if not existing:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        if existing[1] == "utility" and not is_module_enabled("utilities"):
            return {"ok": False, "error": "The 'utilities' module is currently disabled."}, None
        if existing[1] == "citation" and not is_module_enabled("citations"):
            return {"ok": False, "error": "The 'citations' module is currently disabled."}, None
        req_perm = "utilities.manage" if existing[1] == "utility" else ("citations.manage" if existing[1] == "citation" else "settings.manage")
        if not (has_permission(user, "settings.manage") or has_permission(user, req_perm)):
            return {"ok": False, "error": f"Insufficient permissions to update {existing[1]} bill {ref}"}, None
        cur_status = ((existing[2] if len(existing) > 2 else None) or "").strip().lower()
        if cur_status in ("paid", "certified_to_tax", "rolled_over") and args.get("amount_due") is not None:
            return {"ok": False, "error": f"Cannot modify amount_due on a {cur_status} bill"}, None
        sets = [sql.SQL("updated_at = now()")]
        params = []
        if args.get("amount_due") is not None:
            raw_due = str(args["amount_due"]).strip().lstrip("$").replace(",", "")
            try:
                due_val = float(raw_due)
            except (TypeError, ValueError):
                return {"ok": False, "error": "Invalid amount_due: must be a numeric amount"}, None
            if not math.isfinite(due_val) or due_val < 0 or due_val > 1_000_000.0:
                return {"ok": False, "error": "amount_due must be a finite value between $0.00 and $1,000,000"}, None
            sets.append(sql.SQL("amount_due = %s"))
            params.append(f"{due_val:.2f}")
        if args.get("dispute_status") is not None:
            dstat = str(args["dispute_status"]).strip().lower()
            valid_disputes = ("", "none", "contested", "upheld", "dismissed", "waived")
            if dstat not in valid_disputes:
                return {"ok": False, "error": f"Invalid dispute_status '{dstat}'. Must be one of: none, contested, upheld, dismissed, waived"}, None
            sets.append(sql.SQL("dispute_status = %s"))
            params.append("" if dstat == "none" else dstat)
        if args.get("notes") is not None:
            sets.append(sql.SQL("notes = %s"))
            params.append(str(args["notes"]).strip())
        if args.get("due_date"):
            raw_due_date = str(args["due_date"]).strip()
            try:
                date.fromisoformat(raw_due_date)
            except ValueError:
                return {"ok": False, "error": "Invalid due_date (expected YYYY-MM-DD)"}, None
            sets.append(sql.SQL("due_date = %s"))
            params.append(raw_due_date)
        params.append(existing[0])
        row = conn.execute(
            sql.SQL("UPDATE municipal_bills SET {} WHERE id = %s RETURNING id, reference_number, bill_type, account_number").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
        if row[2] == "utility" and row[3]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, row[3])
        record_audit(username, "bill.updated", "municipal_bills", row[0], f"Updated bill {row[1]} via AI assistant", conn=conn)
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
        from ..audit import record_audit
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "User role changes are disabled in demo mode"}, None
        uname = str(args["username"]).strip()
        target = conn.execute(
            "SELECT id, username, role, is_active FROM users WHERE username = %s FOR UPDATE",
            (uname,),
        ).fetchone()
        if not target:
            return {"ok": False, "error": f"User '{uname}' not found"}, None
        target_id, target_uname, cur_role, cur_active = target
        new_role = str(args["role"]).strip() if args.get("role") else None
        new_active = bool(args["is_active"]) if args.get("is_active") is not None else None
        valid_roles = ("council_member", "admin_staff", "non_admin_staff", "applicant", "read_only")
        if new_role is not None and new_role not in valid_roles:
            return {"ok": False, "error": f"Invalid role '{new_role}'. Must be one of: {', '.join(valid_roles)}"}, None
        if target_id == user.get("id"):
            if (new_role is not None and new_role != cur_role) or new_active is False:
                return {"ok": False, "error": "You cannot change your own role or disable your own account"}, None
        if cur_role == "admin":
            if new_role is not None and new_role != "admin":
                return {"ok": False, "error": "Cannot change an administrator's role via the AI assistant"}, None
            if new_active is False:
                active_admins = conn.execute(
                    "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE"
                ).fetchall()
                if not any(r[0] != target_id for r in active_admins):
                    return {"ok": False, "error": "Cannot disable the last active administrator"}, None
        sets = []
        params = []
        if new_role is not None:
            sets.append(sql.SQL("role = %s"))
            params.append(new_role)
            if new_role != cur_role:
                sets.append(sql.SQL("permissions = '[]'::jsonb"))
        if new_active is not None:
            sets.append(sql.SQL("is_active = %s"))
            params.append(new_active)
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(target_id)
        row = conn.execute(
            sql.SQL("UPDATE users SET {} WHERE id = %s RETURNING id, username, role, is_active").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"User '{uname}' not found"}, None
        if new_active is False:
            conn.execute("DELETE FROM sessions WHERE user_id = %s", (target_id,))
            conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (target_id,))
        record_audit(
            username,
            "user.update",
            "users",
            row[0],
            f"Updated user '{row[1]}' (role={row[2]}, is_active={row[3]}) via AI assistant",
            conn=conn,
        )
        return (
            {"ok": True, "user_id": row[0], "username": row[1], "role": row[2], "is_active": row[3]},
            {"tool": name, "summary": f"Updated user '{row[1]}' ({row[2]})", "route": "/app/users"},
        )

    if name == "list_audit_log":
        from ..ai_assistant.tool_helpers import _wrap_untrusted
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
            {"ok": True, "audit_log": [{"id": r[0], "actor": r[1], "action": r[2], "target_type": r[3], "summary": _wrap_untrusted(r[4]), "created_at": r[5].isoformat() if r[5] else None} for r in rows]},
            None,
        )

    return None
