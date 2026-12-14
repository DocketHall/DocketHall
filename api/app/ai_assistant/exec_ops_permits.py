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

"""AI Assistant tool execution handlers."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
import math
import re
import secrets

from psycopg import sql

from ..audit import record_audit
from ..auth import has_permission
from ..blog_utils import validate_optional_email
from ..registry import is_feature_enabled
from .declarations import *  # noqa: F401,F403
from .tool_helpers import *  # noqa: F401,F403
from .tool_helpers import _extract_document_text, _read_storage_object_limited

logger = logging.getLogger(__name__)


def execute_ops_permits_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    if name == "create_permit":
        req_type = str(args.get("permit_type_name") or "").strip()
        req_use = str(args.get("permit_use_name") or "").strip()
        prop_addr = str(args.get("property_address") or "").strip()
        app_name = str(args.get("applicant_name") or username or "Admin Intake").strip()
        try:
            app_email = validate_optional_email(str(args.get("applicant_email") or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}, None
        app_phone = str(args.get("applicant_phone") or "").strip()
        desc = str(args.get("description") or "").strip()

        t_row = conn.execute(
            "SELECT id, name, kind FROM permit_types WHERE is_active = TRUE AND LOWER(name) = LOWER(%s) "
            "UNION ALL SELECT id, name, kind FROM permit_types WHERE is_active = TRUE AND name ILIKE %s LIMIT 1",
            (req_type, f"%{req_type}%"),
        ).fetchone()
        if not t_row:
            return {"ok": False, "error": f"Permit type '{req_type}' not found"}, None
        t_id, t_name, t_kind = t_row

        u_row = None
        if req_use:
            u_row = conn.execute(
                "SELECT id, name, fee_amount FROM permit_uses WHERE permit_type_id = %s AND is_active = TRUE AND (LOWER(name) = LOWER(%s) OR name ILIKE %s) LIMIT 1",
                (t_id, req_use, f"%{req_use}%"),
            ).fetchone()
        if not u_row:
            u_row = conn.execute(
                "SELECT id, name, fee_amount FROM permit_uses WHERE permit_type_id = %s AND is_active = TRUE ORDER BY sort_order ASC, id ASC LIMIT 1",
                (t_id,),
            ).fetchone()
        u_id = u_row[0] if u_row else None
        u_name = u_row[1] if u_row else t_name
        fee_amt = u_row[2] if u_row else ""

        year = datetime.now(timezone.utc).year
        uid = user.get("id") if isinstance(user.get("id"), int) and user.get("id") > 0 else None
        temp_pnum = f"PRM-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, property_address, project_description, fee_amount, accepted_terms, permit_kind, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE, %s, 'submitted') RETURNING id",
            (temp_pnum, uid, username, t_id, u_id, t_name, u_name, app_name, app_email, app_phone, prop_addr, desc, fee_amt, t_kind or "construction"),
        ).fetchone()
        pid = row[0]
        pnum = f"PRM-{year}-{pid:04d}"
        conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (pnum, pid))
        return (
            {"ok": True, "permit_id": pid, "permit_number": pnum, "permit_type": t_name, "permit_use": u_name, "property_address": prop_addr, "fee_amount": fee_amt},
            {"tool": name, "summary": f"Created {t_name} ({pnum}) for {prop_addr}", "route": "/app/permits-review"},
        )

    if name == "update_permit_status":
        from ..permits.helpers import (
            _check_contractor_compliance,
            _get_permit_or_404,
            _maybe_trigger_as_built_pending,
        )
        from ..permits.schema import PERMIT_STATUSES
        pnum = str(args.get("permit_number") or "").strip()
        status = str(args.get("status") or "").strip().lower()
        if status not in PERMIT_STATUSES:
            return {"ok": False, "error": f"Invalid permit status '{status}'. Must be one of: {', '.join(PERMIT_STATUSES)}"}, None
        notes = str(args.get("notes") or "").strip()
        p_lock = conn.execute(
            "SELECT id FROM permits WHERE UPPER(permit_number) = UPPER(%s) FOR UPDATE",
            (pnum,),
        ).fetchone()
        if not p_lock:
            return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
        pid = p_lock[0]
        cur = _get_permit_or_404(conn, pid, include_internal=True)
        if status == "closed":
            if cur.get("requires_as_built") and cur.get("as_built_status") != "approved":
                return {"ok": False, "error": "Waiting on approved As-Built drawing."}, None
            bal_cents = int((cur.get("fee_summary") or {}).get("balance_due_cents") or 0)
            if bal_cents > 0:
                return {
                    "ok": False,
                    "error": f"Balance due of ${bal_cents / 100:,.2f} remains unpaid. Record payment or override in Permits Review.",
                }, None
        if status == "issued" and cur.get("unmet_prerequisites"):
            prereq_list = ", ".join(p["permit_number"] for p in cur["unmet_prerequisites"])
            return {
                "ok": False,
                "error": f"Prerequisite permit(s) must be approved before issuance: {prereq_list}",
            }, None
        if status == "issued" and (cur.get("contractor_id") is not None or (cur.get("contractor_license") or "").strip()):
            comp = _check_contractor_compliance(
                conn,
                cur.get("contractor_license") or "",
                contractor_id=cur.get("contractor_id"),
            )
            if comp["matched"] and not comp["compliant"]:
                return {
                    "ok": False,
                    "error": "Contractor Compliance Gate failed before issuance: " + "; ".join(comp["issues"]),
                }, None
        issued_clause = sql.SQL(", issued_at = COALESCE(issued_at, now())") if status == "issued" else sql.SQL("")
        closed_clause = sql.SQL(", closed_at = COALESCE(closed_at, now())") if status == "closed" else sql.SQL("")
        exp_clause = sql.SQL("")
        exp_params: tuple = ()
        if status == "issued" and not cur.get("expires_at") and cur.get("permit_type_id"):
            rule_row = conn.execute(
                "SELECT expiration_rule FROM permit_types WHERE id = %s",
                (cur["permit_type_id"],),
            ).fetchone()
            rule = rule_row[0] if rule_row else "none"
            if rule == "calendar_year":
                exp_clause = sql.SQL(", expires_at = %s")
                exp_params = (f"{date.today().year}-12-31",)
            elif rule == "one_year":
                exp_clause = sql.SQL(", expires_at = %s")
                exp_params = ((date.today() + timedelta(days=365)).isoformat(),)
        row = conn.execute(
            sql.SQL(
                "UPDATE permits SET status = %s, review_notes = CASE WHEN %s <> '' THEN %s ELSE review_notes END, "
                "reviewed_by = %s, updated_at = now(){}{}{} WHERE id = %s RETURNING id, permit_number, status"
            ).format(issued_clause, closed_clause, exp_clause),
            (status, notes, notes, username, *exp_params, pid),
        ).fetchone()
        if status == "issued":
            _maybe_trigger_as_built_pending(conn, pid)
        if status != cur["status"]:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, %s, %s, %s)",
                (pid, f"Status -> {status}", username, notes),
            )
            record_audit(
                username,
                "permit.status_changed",
                "permits",
                row[1],
                f"{row[1]}: {cur['status']} -> {status}",
                conn=conn,
            )
        elif notes and notes != (cur.get("review_notes") or ""):
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Review Updated', %s, %s)",
                (pid, username, notes),
            )
        return (
            {"ok": True, "permit_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Updated {row[1]} status to {row[2]}", "route": "/app/permits-review"},
        )

    if name == "schedule_inspection":
        if not is_feature_enabled("permits", "inspections"):
            return {"ok": False, "error": "Permit inspections are disabled in Modules -> City Permitting."}, None
        pnum = str(args.get("permit_number") or "").strip()
        itype = str(args.get("inspection_type") or "Site Inspection").strip()
        sdate = str(args.get("scheduled_date") or "").strip()
        insp = str(args.get("inspector") or "").strip()
        notes = str(args.get("notes") or "").strip()
        p_row = conn.execute("SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)", (pnum,)).fetchone()
        if not p_row:
            return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
        row = conn.execute(
            "INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, inspector, result, notes) "
            "VALUES (%s, %s, %s, %s, 'scheduled', %s) RETURNING id",
            (p_row[0], itype, sdate, insp, notes),
        ).fetchone()
        return (
            {"ok": True, "inspection_id": row[0], "permit_number": p_row[1], "inspection_type": itype, "scheduled_date": sdate},
            {"tool": name, "summary": f"Scheduled {itype} on {p_row[1]} for {sdate}", "route": "/app/field-inspector"},
        )

    if name == "list_permits":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("status") or "").strip().lower()
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, fee_amount "
            "FROM permits WHERE (%s = '' OR property_address ILIKE %s OR permit_number ILIKE %s OR permit_type_name ILIKE %s) "
            "AND (%s = '' OR status = %s) ORDER BY id DESC LIMIT 12",
            (q, like, like, like, st_f, st_f),
        ).fetchall()
        return (
            {"ok": True, "permits": [{"permit_number": r[0], "type": r[1], "use": r[2], "address": r[3], "status": r[4], "fee": r[5]} for r in rows]},
            None,
        )

    if name == "get_permit_details":
        pnum = str(args.get("permit_number") or "").strip()
        row = conn.execute(
            "SELECT id, permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, "
            "applicant_phone, owner_name, property_address, parcel_id, project_description, estimated_value, "
            "status, fee_amount, payment_status, review_notes, custom_data, planning_data "
            "FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
            (pnum,),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
        docs = conn.execute(
            "SELECT id, filename, doc_category, content_type, size_bytes, is_superseded, revision_round "
            "FROM permit_documents WHERE permit_id = %s ORDER BY id ASC",
            (row[0],),
        ).fetchall()
        return (
            {
                "ok": True,
                "permit": {
                    "permit_number": row[1],
                    "type": row[2],
                    "use": row[3],
                    "applicant_name": row[4],
                    "applicant_email": row[5],
                    "applicant_phone": row[6],
                    "owner_name": row[7],
                    "property_address": row[8],
                    "parcel_id": row[9],
                    "project_description": row[10],
                    "estimated_value": row[11],
                    "status": row[12],
                    "fee_amount": row[13],
                    "payment_status": row[14],
                    "review_notes": row[15],
                    "custom_data": row[16] or {},
                    "planning_data": row[17] or {},
                    "documents": [
                        {
                            "id": d[0],
                            "filename": d[1],
                            "doc_type": d[2],
                            "content_type": d[3],
                            "size_bytes": d[4],
                            "is_superseded": bool(d[5]),
                            "revision_round": d[6] if d[6] is not None else 1,
                        }
                        for d in docs
                    ],
                },
            },
            None,
        )

    if name == "read_permit_document":
        if not is_feature_enabled("ai_assistant", "permit_document_reading"):
            return ({"ok": False, "error": "Permit attachment reading is disabled in Modules -> Ask City Hall (AI)."}, None)
        pnum = str(args.get("permit_number") or "").strip()
        prow = conn.execute(
            "SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
            (pnum,),
        ).fetchone()
        if not prow:
            return ({"ok": False, "error": f"Permit '{pnum}' not found"}, None)
        permit_id, canonical_pnum = prow[0], prow[1]
        doc_id = args.get("document_id")
        if doc_id is not None:
            doc_rows = conn.execute(
                "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
                "FROM permit_documents WHERE permit_id = %s AND id = %s",
                (permit_id, int(doc_id)),
            ).fetchall()
        else:
            doc_rows = conn.execute(
                "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
                "FROM permit_documents WHERE permit_id = %s AND COALESCE(is_superseded, FALSE) = FALSE "
                "ORDER BY id ASC LIMIT 8",
                (permit_id,),
            ).fetchall()
        if not doc_rows:
            return ({"ok": True, "permit_number": canonical_pnum, "documents": []}, None)
        from ..agendas import _bucket
        from ..storage import get_storage_client
        bucket = _bucket()
        client = get_storage_client()
        extracted: list[dict] = []
        for did, fname_doc, dcat, ctype, obj_key, is_sup in doc_rows:
            try:
                obj = client.get_object(bucket, obj_key)
                try:
                    data = _read_storage_object_limited(obj)
                finally:
                    obj.close()
                    obj.release_conn()
                text, truncated = _extract_document_text(fname_doc, ctype or "", data)
            except ValueError as exc:
                text, truncated = f"[Unable to read {fname_doc}: {exc}]", False
            except Exception:
                logger.warning("Unable to read permit document id=%s", did, exc_info=True)
                text, truncated = f"[Unable to read {fname_doc}]", False
            extracted.append({
                "id": did,
                "filename": fname_doc,
                "doc_type": dcat,
                "is_superseded": bool(is_sup),
                "text": text,
                "truncated": truncated,
            })
        return ({"ok": True, "permit_number": canonical_pnum, "documents": extracted}, None)

    if name == "list_complaints":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("status") or "").strip().lower()
        like = f"%{q}%"
        is_mgr = has_permission(user, "complaints.manage")
        owner_clause = "" if is_mgr else "AND complainant_user_id = %s "
        c_params: list = [q, like, like, like, like, st_f, st_f]
        if not is_mgr:
            c_params.append(user["id"])
        rows = conn.execute(
            "SELECT complaint_number, subject_property_address, ordinance_section, conduct_description, status, enforcement_stage, date_observed "
            "FROM complaints WHERE (%s = '' OR complaint_number ILIKE %s OR subject_property_address ILIKE %s OR ordinance_section ILIKE %s OR conduct_description ILIKE %s) "
            f"AND (%s = '' OR LOWER(status) = %s) {owner_clause}ORDER BY id DESC LIMIT 12",
            tuple(c_params),
        ).fetchall()
        return (
            {
                "ok": True,
                "complaints": [
                    {
                        "complaint_number": r[0],
                        "property_address": r[1],
                        "ordinance_section": r[2],
                        "description": (r[3] or "")[:300],
                        "status": r[4],
                        "enforcement_stage": r[5],
                        "date_observed": r[6],
                    }
                    for r in rows
                ],
            },
            None,
        )

    if name == "get_complaint_details":
        cnum = str(args.get("complaint_number") or "").strip()
        candidates = [cnum]
        m_cmp = re.match(r"^(CMP-\d{4}-)(\d+)$", cnum, re.IGNORECASE)
        if m_cmp:
            candidates.append(f"{m_cmp.group(1)}{int(m_cmp.group(2)):04d}")
        row = None
        is_mgr = has_permission(user, "complaints.manage")
        owner_clause = "" if is_mgr else " AND complainant_user_id = %s"
        for cand in candidates:
            c_q_params = (cand,) if is_mgr else (cand, user["id"])
            row = conn.execute(
                "SELECT id, complaint_number, intake_channel, is_anonymous, complainant_name, "
                "subject_property_address, subject_person_name, ordinance_section, conduct_description, "
                "date_observed, status, assigned_to, investigation_report, enforcement_stage, "
                "nov_required_action, nov_compliance_deadline, final_resolution "
                f"FROM complaints WHERE UPPER(complaint_number) = UPPER(%s){owner_clause}",
                c_q_params,
            ).fetchone()
            if row:
                break
        if not row:
            return {"ok": False, "error": f"Complaint '{cnum}' not found"}, None
        can_private = has_permission(user, "complaints.view_private")
        docs = conn.execute(
            "SELECT filename, doc_category, title, content_type, size_bytes, is_confidential "
            "FROM complaint_documents WHERE complaint_id = %s ORDER BY id ASC",
            (row[0],),
        ).fetchall()
        return (
            {
                "ok": True,
                "complaint": {
                    "complaint_number": row[1],
                    "intake_channel": row[2],
                    "is_anonymous": row[3],
                    "complainant_name": (row[4] if can_private and not row[3] else "[Redacted]"),
                    "subject_property_address": row[5],
                    "subject_person_name": row[6],
                    "ordinance_section": row[7],
                    "conduct_description": row[8],
                    "date_observed": row[9],
                    "status": row[10],
                    "assigned_to": row[11],
                    "investigation_report": row[12],
                    "enforcement_stage": row[13],
                    "nov_required_action": row[14],
                    "nov_compliance_deadline": row[15],
                    "final_resolution": row[16],
                    "documents": [
                        {"filename": d[0], "category": d[1], "title": d[2], "content_type": d[3], "size_bytes": d[4]}
                        for d in docs
                        if can_private or not d[5]
                    ],
                },
            },
            None,
        )

    if name == "create_complaint":
        addr = str(args.get("property_address") or "").strip()
        desc = str(args.get("description") or "").strip()
        ord_sec = str(args.get("ordinance_section") or "").strip()
        cname = str(args.get("complainant_name") or "").strip()
        anon = bool(args.get("is_anonymous", not bool(cname)))
        year = datetime.now(timezone.utc).year
        is_staff_logger = user.get("role") not in ("applicant", "read_only")
        intake_channel = "staff_oral" if is_staff_logger else "portal"
        complainant_uid = None if is_staff_logger else (user.get("id") if isinstance(user.get("id"), int) and user.get("id") > 0 else None)
        temp_cnum = f"CMP-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO complaints (complaint_number, intake_channel, is_anonymous, complainant_user_id, complainant_name, subject_property_address, ordinance_section, conduct_description) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (temp_cnum, intake_channel, anon, complainant_uid, cname, addr, ord_sec, desc),
        ).fetchone()
        cid = row[0]
        cnum = f"CMP-{year}-{cid:04d}-{secrets.token_hex(4).upper()}"
        conn.execute("UPDATE complaints SET complaint_number = %s WHERE id = %s", (cnum, cid))
        return (
            {"ok": True, "complaint_id": cid, "complaint_number": cnum, "property_address": addr},
            {"tool": name, "summary": f"Logged complaint {cnum}" + (f" ({addr})" if addr else ""), "route": "/app/complaints-manage"},
        )

    if name == "create_work_order":
        cat = str(args.get("category") or "Pothole / Street").strip()
        loc = str(args.get("location") or "").strip()
        desc = str(args.get("description") or "").strip()
        prio = str(args.get("priority") or "normal").strip().lower()
        if prio not in ("low", "normal", "high", "urgent"):
            prio = "normal"
        year = datetime.now(timezone.utc).year
        temp_wnum = f"WO-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO public_works_orders (work_order_number, category, location, description, priority) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (temp_wnum, cat, loc, desc, prio),
        ).fetchone()
        wid = row[0]
        wnum = f"WO-{year}-{wid:04d}-{secrets.token_hex(4).upper()}"
        conn.execute("UPDATE public_works_orders SET work_order_number = %s WHERE id = %s", (wnum, wid))
        return (
            {"ok": True, "work_order_id": wid, "work_order_number": wnum, "location": loc},
            {"tool": name, "summary": f"Created work order {wnum} ({loc})", "route": "/app/complaints-manage"},
        )

    if name == "create_public_record":
        title = str(args.get("title") or "").strip()
        cat = str(args.get("category") or "Policy").strip()
        cp = str(args.get("counterparty") or "").strip()
        notes = str(args.get("notes") or "").strip()
        is_pub = bool(args.get("is_public", True))
        year = datetime.now(timezone.utc).year
        temp_dnum = f"REC-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO repository_documents (doc_number, category, title, counterparty, notes, is_public, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (temp_dnum, cat, title, cp, notes, is_pub, username),
        ).fetchone()
        did = row[0]
        dnum = f"REC-{year}-{did:04d}"
        conn.execute("UPDATE repository_documents SET doc_number = %s WHERE id = %s", (dnum, did))
        return (
            {"ok": True, "record_id": did, "doc_number": dnum, "title": title, "category": cat},
            {"tool": name, "summary": f"Created {cat} {dnum}: {title}", "route": "/app/records-repo"},
        )

    if name == "add_contractor_license":
        bname = str(args.get("business_name") or "").strip()
        lnum = str(args.get("license_number") or "").strip()
        ltype = str(args.get("license_type") or "General Contractor").strip()
        try:
            email = validate_optional_email(str(args.get("email") or ""))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}, None
        phone = str(args.get("phone") or "").strip()
        row = conn.execute(
            "INSERT INTO contractor_licenses (business_name, license_number, license_type, email, phone) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (bname, lnum, ltype, email, phone),
        ).fetchone()
        return (
            {"ok": True, "contractor_id": row[0], "business_name": bname, "license_number": lnum},
            {"tool": name, "summary": f"Added contractor: {bname} ({lnum})", "route": "/app/contractors"},
        )

    if name == "create_utility_bill":
        acct = str(args.get("account_number") or "").strip()
        pname = str(args.get("payer_name") or "").strip()
        addr = str(args.get("service_address") or "").strip()
        raw_amt = str(args.get("amount_due") or "").strip().lstrip("$").replace(",", "")
        try:
            amt_val = float(raw_amt)
        except (TypeError, ValueError):
            return {"ok": False, "error": "amount_due must be a valid positive dollar amount"}, None
        if not math.isfinite(amt_val) or amt_val <= 0.0 or amt_val > 1_000_000.0:
            return {"ok": False, "error": "amount_due must be a finite value between $0.01 and $1,000,000"}, None
        amt = f"{amt_val:.2f}"
        due = str(args.get("due_date") or "").strip()
        desc = str(args.get("description") or "Quarterly Utility Bill").strip()
        year = datetime.now(timezone.utc).year
        temp_ref = f"UTL-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO municipal_bills (reference_number, bill_type, account_number, payer_name, service_address, description, amount_due, due_date, created_by) "
            "VALUES (%s, 'utility', %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (temp_ref, acct, pname, addr, desc, amt, due, username),
        ).fetchone()
        bid = row[0]
        ref = f"UTL-{year}-{bid:04d}-{secrets.token_hex(4).upper()}"
        conn.execute("UPDATE municipal_bills SET reference_number = %s WHERE id = %s", (ref, bid))
        return (
            {"ok": True, "bill_id": bid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
            {"tool": name, "summary": f"Created utility bill {ref} (${amt}) for {pname}", "route": "/app/utilities-manage"},
        )

    if name == "create_citation":
        pname = str(args.get("payer_name") or "").strip()
        addr = str(args.get("service_address") or "").strip()
        desc = str(args.get("description") or "").strip()
        raw_amt = str(args.get("amount_due") or "").strip().lstrip("$").replace(",", "")
        try:
            amt_val = float(raw_amt)
        except (TypeError, ValueError):
            return {"ok": False, "error": "amount_due must be a valid positive dollar amount"}, None
        if not math.isfinite(amt_val) or amt_val <= 0.0 or amt_val > 1_000_000.0:
            return {"ok": False, "error": "amount_due must be a finite value between $0.01 and $1,000,000"}, None
        amt = f"{amt_val:.2f}"
        due = str(args.get("due_date") or "").strip()
        year = datetime.now(timezone.utc).year
        temp_ref = f"CIT-{year}-{secrets.token_hex(6).upper()}"
        row = conn.execute(
            "INSERT INTO municipal_bills (reference_number, bill_type, payer_name, service_address, description, amount_due, due_date, created_by) "
            "VALUES (%s, 'citation', %s, %s, %s, %s, %s, %s) RETURNING id",
            (temp_ref, pname, addr, desc, amt, due, username),
        ).fetchone()
        cid = row[0]
        ref = f"CIT-{year}-{cid:04d}-{secrets.token_hex(4).upper()}"
        conn.execute("UPDATE municipal_bills SET reference_number = %s WHERE id = %s", (ref, cid))
        return (
            {"ok": True, "citation_id": cid, "reference_number": ref, "payer_name": pname, "amount_due": amt},
            {"tool": name, "summary": f"Issued citation {ref} (${amt}) to {pname}", "route": "/app/citations-manage"},
        )

    if name == "toggle_module":
        from ..auth import is_demo_mode
        from ..registry import get_all_registered_modules
        if is_demo_mode():
            return {"ok": False, "error": "Toggling modules is disabled in demo mode"}, None
        mid = str(args.get("module_id") or "").strip().lower()
        valid_modules = {m.id for m in get_all_registered_modules()}
        if mid not in valid_modules:
            return {"ok": False, "error": f"Unknown module '{mid}'"}, None
        en = bool(args.get("enabled", True))
        conn.execute(
            "INSERT INTO core_modules (module_id, enabled, updated_at) VALUES (%s, %s, now()) "
            "ON CONFLICT (module_id) DO UPDATE SET enabled = EXCLUDED.enabled, updated_at = now()",
            (mid, en),
        )
        record_audit(
            username,
            "module.enabled" if en else "module.disabled",
            "modules",
            mid,
            f"{'Enabled' if en else 'Disabled'} module '{mid}' via AI assistant",
            conn=conn,
        )
        return (
            {"ok": True, "module_id": mid, "enabled": en},
            {"tool": name, "summary": f"{'Enabled' if en else 'Disabled'} module '{mid}'", "route": "/app/modules"},
        )

    if name == "update_branding":
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "Updating city branding is disabled in demo mode"}, None
        updates: list[sql.Composable] = []
        params = []
        for col in ("city_title", "meeting_time", "meeting_location", "footer_text"):
            if args.get(col) is not None and str(args[col]).strip():
                updates.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
                params.append(str(args[col]).strip())
        if updates:
            conn.execute(
                sql.SQL("UPDATE agenda_preferences SET {}, updated_at = now() WHERE id = 1").format(
                    sql.SQL(", ").join(updates)
                ),
                tuple(params),
            )
        return (
            {"ok": True, "updated": list(args.keys())},
            {"tool": name, "summary": "Updated city branding/preferences", "route": "/app/preferences-general"},
        )

    if name == "list_inspections":
        pnum = str(args.get("permit_number") or "").strip()
        res_f = str(args.get("result") or "").strip().lower()
        rows = conn.execute(
            "SELECT p.permit_number, p.property_address, i.inspection_type, i.scheduled_date, i.inspector, i.result, i.notes "
            "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
            "WHERE (%s = '' OR UPPER(p.permit_number) = UPPER(%s)) "
            "AND (%s = '' OR LOWER(i.result) = %s) ORDER BY i.id DESC LIMIT 20",
            (pnum, pnum, res_f, res_f),
        ).fetchall()
        return (
            {
                "ok": True,
                "inspections": [
                    {"permit_number": r[0], "property_address": r[1], "inspection_type": r[2], "scheduled_date": r[3], "inspector": r[4], "result": r[5], "notes": (r[6] or "")[:200]}
                    for r in rows
                ],
            },
            None,
        )

    if name == "list_work_orders":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("status") or "").strip().lower()
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT work_order_number, category, location, description, priority, status, assigned_crew "
            "FROM public_works_orders "
            "WHERE (%s = '' OR work_order_number ILIKE %s OR location ILIKE %s OR description ILIKE %s OR category ILIKE %s) "
            "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 15",
            (q, like, like, like, like, st_f, st_f),
        ).fetchall()
        return (
            {
                "ok": True,
                "work_orders": [
                    {"work_order_number": r[0], "category": r[1], "location": r[2], "description": (r[3] or "")[:250], "priority": r[4], "status": r[5], "assigned_crew": r[6]}
                    for r in rows
                ],
            },
            None,
        )

    if name == "list_contractor_licenses":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("status") or "").strip().lower()
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT license_number, business_name, license_type, contact_name, email, phone, license_expires_at, status "
            "FROM contractor_licenses "
            "WHERE (%s = '' OR business_name ILIKE %s OR license_number ILIKE %s OR license_type ILIKE %s) "
            "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 20",
            (q, like, like, like, st_f, st_f),
        ).fetchall()
        return (
            {
                "ok": True,
                "contractors": [
                    {"license_number": r[0], "business_name": r[1], "license_type": r[2], "contact_name": r[3], "email": r[4], "phone": r[5], "expires_at": r[6].isoformat() if r[6] else None, "status": r[7]}
                    for r in rows
                ],
            },
            None,
        )

    if name == "list_utility_bills":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("payment_status") or "").strip().lower()
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT reference_number, account_number, payer_name, service_address, amount_due, due_date, payment_status "
            "FROM municipal_bills WHERE bill_type = 'utility' "
            "AND (%s = '' OR reference_number ILIKE %s OR account_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s) "
            "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
            (q, like, like, like, like, st_f, st_f),
        ).fetchall()
        return (
            {
                "ok": True,
                "utility_bills": [
                    {"reference_number": r[0], "account_number": r[1], "payer_name": r[2], "service_address": r[3], "amount_due": r[4], "due_date": r[5], "payment_status": r[6]}
                    for r in rows
                ],
            },
            None,
        )

    if name == "list_citations":
        q = str(args.get("query") or "").strip()
        st_f = str(args.get("payment_status") or "").strip().lower()
        like = f"%{q}%"
        rows = conn.execute(
            "SELECT reference_number, payer_name, service_address, description, amount_due, due_date, payment_status "
            "FROM municipal_bills WHERE bill_type = 'citation' "
            "AND (%s = '' OR reference_number ILIKE %s OR payer_name ILIKE %s OR service_address ILIKE %s OR description ILIKE %s) "
            "AND (%s = '' OR LOWER(payment_status) = %s) ORDER BY id DESC LIMIT 20",
            (q, like, like, like, like, st_f, st_f),
        ).fetchall()
        return (
            {
                "ok": True,
                "citations": [
                    {"reference_number": r[0], "payer_name": r[1], "service_address": r[2], "description": (r[3] or "")[:200], "amount_due": r[4], "due_date": r[5], "payment_status": r[6]}
                    for r in rows
                ],
            },
            None,
        )

    if name == "list_compliance_programs":
        q = str(args.get("query") or "").strip()
        ptype = str(args.get("program_type") or "").strip()
        st_f = str(args.get("status") or "").strip().lower()
        terms = _extract_search_terms(q)
        where_parts = []
        params: list = []
        where_parts: list[sql.Composable] = []
        if terms:
            term_clauses = sql.SQL(" AND ").join(
                sql.SQL("(property_address ILIKE %s OR parcel_id ILIKE %s OR owner_name ILIKE %s OR certificate_number ILIKE %s OR program_type ILIKE %s)")
                for _ in terms
            )
            where_parts.append(sql.SQL("({})").format(term_clauses))
            for t in terms:
                like = f"%{t}%"
                params.extend([like, like, like, like, like])
        if ptype:
            where_parts.append(sql.SQL("program_type ILIKE %s"))
            params.append(f"%{ptype}%")
        if st_f:
            where_parts.append(sql.SQL("LOWER(status) = %s"))
            params.append(st_f)
        where_sql = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_parts) + sql.SQL(" ")) if where_parts else sql.SQL("")
        rows = conn.execute(
            sql.SQL(
                "SELECT id, program_type, property_address, parcel_id, unit_count, owner_name, local_agent_name, "
                "cycle_months, last_inspected_date, next_inspection_date, last_result, inspector, certificate_number, status, notes "
                "FROM recurring_compliance_programs {}ORDER BY next_inspection_date ASC NULLS LAST, id DESC LIMIT 20"
            ).format(where_sql),
            tuple(params),
        ).fetchall()
        return (
            {
                "ok": True,
                "compliance_programs": [
                    {
                        "id": r[0],
                        "program_type": r[1],
                        "property_address": r[2],
                        "parcel_id": r[3],
                        "unit_count": r[4],
                        "owner_name": r[5],
                        "local_agent_name": r[6],
                        "cycle_months": r[7],
                        "last_inspected_date": r[8].isoformat() if r[8] else None,
                        "next_inspection_date": r[9].isoformat() if r[9] else None,
                        "last_result": r[10],
                        "inspector": r[11],
                        "certificate_number": r[12],
                        "status": r[13],
                        "notes": (r[14] or "")[:300],
                    }
                    for r in rows
                ],
            },
            None,
        )


    return None
