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

from datetime import date, datetime, timezone
from psycopg import sql

def _check_agenda_mutable(conn, agenda_id: int) -> str | None:
    from fastapi import HTTPException
    from ..agendas.helpers import _require_agenda_not_finalized

    try:
        _require_agenda_not_finalized(conn, agenda_id, f"Agenda #{agenda_id} not found")
    except HTTPException as exc:
        return str(exc.detail)
    return None


def delete_agenda_item_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    """Delete an agenda item inside a transaction and remove attached S3 objects post-commit."""
    from ..auth import is_demo_mode
    from ..audit import record_audit
    from ..agendas.helpers import _renumber_items, _touch_agenda
    from ..agendas.schema import _remove_storage_objects
    from ..db import pool

    if is_demo_mode():
        return {"ok": False, "error": "Deleting agenda items is disabled in demo mode"}, None
    ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
    keys: list[str] = []
    with pool.connection() as conn, conn.transaction():
        err = _check_agenda_mutable(conn, ag_id)
        if err:
            return {"ok": False, "error": err}, None
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT object_key FROM agenda_documents WHERE agenda_item_id = %s AND object_key <> '' FOR UPDATE",
                (item_id,),
            ).fetchall()
        ]
        row = conn.execute(
            "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING title",
            (item_id, ag_id),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
        _renumber_items(conn, ag_id)
        _touch_agenda(conn, ag_id)
        if keys:
            still_referenced = {
                r[0]
                for r in conn.execute(
                    "SELECT object_key FROM agenda_documents WHERE object_key = ANY(%s)",
                    (keys,),
                ).fetchall()
            }
            keys = [k for k in keys if k not in still_referenced]
        record_audit(
            user["username"],
            "agenda.item_deleted",
            "agenda_items",
            str(item_id),
            f"Deleted item '{row[0]}' from agenda #{ag_id} via AI assistant",
            conn=conn,
        )
    if keys:
        _remove_storage_objects(keys)
    return (
        {"ok": True, "agenda_id": ag_id, "deleted_item_id": item_id},
        {"tool": "delete_agenda_item", "summary": f"Deleted item '{row[0]}' from agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def execute_civic_ext_tool(conn, name: str, args: dict, user: dict, username: str) -> tuple[dict, dict | None] | None:
    if name == "delete_agenda_item":
        return delete_agenda_item_tool(args, user)

    if name == "merge_agenda_items":
        from ..auth import is_demo_mode
        if is_demo_mode():
            return {"ok": False, "error": "Merging agenda items is disabled in demo mode"}, None
        ag_id = int(args["agenda_id"])
        err = _check_agenda_mutable(conn, ag_id)
        if err:
            return {"ok": False, "error": err}, None
        keep_id = int(args["keep_item_id"])
        rem_id = int(args["remove_item_id"])
        if keep_id == rem_id:
            return {"ok": False, "error": "keep_item_id and remove_item_id must be different"}, None
        keep_row = conn.execute("SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s", (keep_id, ag_id)).fetchone()
        rem_row = conn.execute("SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s", (rem_id, ag_id)).fetchone()
        if not keep_row or not rem_row:
            return {"ok": False, "error": f"Both items (#{keep_id}, #{rem_id}) must exist on agenda #{ag_id}"}, None
        new_title = str(args["title"]).strip()
        sets: list[sql.Composable] = [sql.SQL("title = %s")]
        params: list = [new_title]
        for k, col in [("description", "description"), ("recommended_motion", "recommended_motion"), ("fiscal_impact", "fiscal_impact")]:
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
                params.append(str(args[k]).strip())
        params.extend([keep_id, ag_id])
        conn.execute(
            sql.SQL("UPDATE agenda_items SET {} WHERE id = %s AND agenda_id = %s").format(sql.SQL(", ").join(sets)),
            tuple(params),
        )
        next_doc_pos = conn.execute("SELECT COALESCE(MAX(position), 0) FROM agenda_documents WHERE agenda_item_id = %s", (keep_id,)).fetchone()[0]
        conn.execute(
            "UPDATE agenda_documents SET agenda_item_id = %s, position = position + %s WHERE agenda_item_id = %s",
            (keep_id, next_doc_pos, rem_id),
        )
        conn.execute("DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s", (rem_id, ag_id))
        from ..agendas.helpers import _renumber_items, _touch_agenda
        _renumber_items(conn, ag_id)
        _touch_agenda(conn, ag_id)
        return (
            {"ok": True, "agenda_id": ag_id, "kept_item_id": keep_id, "removed_item_id": rem_id, "title": new_title},
            {"tool": name, "summary": f"Merged '{rem_row[1]}' into '{new_title}' on agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "update_todo":
        tid = int(args["todo_id"])
        sets, params = [], []
        if args.get("todo_status") is not None:
            tstat = str(args["todo_status"]).strip().lower()
            valid_todo_statuses = ("open", "in_progress", "done")
            if tstat not in valid_todo_statuses:
                return {"ok": False, "error": f"Invalid todo_status '{tstat}'. Must be one of: {', '.join(valid_todo_statuses)}"}, None
            sets.append(sql.SQL("todo_status = %s"))
            params.append(tstat)
        for k, col in [("title", "title"), ("assigned_to", "assigned_to"), ("notes", "description")]:
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
                params.append(str(args[k]).strip())
        if args.get("due_date"):
            sets.append(sql.SQL("target_date = %s"))
            params.append(date.fromisoformat(str(args["due_date"]).strip()))
        if not sets:
            return {"ok": False, "error": "No fields provided to update"}, None
        params.append(tid)
        row = conn.execute(
            sql.SQL("UPDATE agenda_items SET {} WHERE id = %s AND agenda_id IS NULL RETURNING id, title, todo_status").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Backlog todo #{tid} not found"}, None
        from ..agendas.helpers import _touch_agenda
        _touch_agenda(conn, ag_id)
        return (
            {"ok": True, "todo_id": row[0], "title": row[1], "todo_status": row[2]},
            {"tool": name, "summary": f"Updated todo '{row[1]}' ({row[2]})", "route": "/app/backlog"},
        )

    if name == "assign_todo_to_agenda":
        tid, ag_id = int(args["todo_id"]), int(args["agenda_id"])
        sec = str(args.get("section_name") or "New Business").strip() or "New Business"
        err = _check_agenda_mutable(conn, ag_id)
        if err:
            return {"ok": False, "error": err}, None
        next_pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
        row = conn.execute(
            "UPDATE agenda_items SET agenda_id = %s, section = %s, position = %s WHERE id = %s AND agenda_id IS NULL RETURNING id, title",
            (ag_id, sec, next_pos, tid),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Backlog todo #{tid} not found"}, None
        from ..agendas.helpers import _touch_agenda
        _touch_agenda(conn, ag_id)
        return (
            {"ok": True, "item_id": row[0], "agenda_id": ag_id, "title": row[1]},
            {"tool": name, "summary": f"Assigned '{row[1]}' to agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "list_council_submissions":
        from ..auth import has_permission
        lim = max(1, min(int(args.get("limit") or 12), 25))
        st = str(args.get("status") or "").strip().lower()
        is_mgr = has_permission(user, "agendas.manage")
        clauses: list[sql.Composable] = []
        params: list = []
        if not is_mgr:
            clauses.append(sql.SQL("submitted_by = %s"))
            params.append(user["id"])
        if st:
            clauses.append(sql.SQL("status = %s"))
            params.append(st)
        where_sql = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses) + sql.SQL(" ")) if clauses else sql.SQL("")
        params.append(lim)
        rows = conn.execute(
            sql.SQL(
                "SELECT id, title, section, submitted_username, status, target_date, description "
                "FROM council_submissions {}ORDER BY id DESC LIMIT %s"
            ).format(where_sql),
            tuple(params),
        ).fetchall()
        return (
            {"ok": True, "submissions": [{"id": r[0], "title": r[1], "section": r[2], "submitted_by": r[3], "status": r[4], "target_date": r[5].isoformat() if r[5] else None, "description": (r[6] or "")[:500]} for r in rows]},
            None,
        )

    if name == "propose_agenda_item":
        title = str(args.get("title") or "").strip()
        if not title:
            return {"ok": False, "error": "Proposal title is required"}, None
        desc = str(args.get("description") or "").strip()
        sec = str(args.get("section") or "New Business").strip() or "New Business"
        motion = str(args.get("recommended_motion") or "").strip()
        fiscal = str(args.get("fiscal_impact") or "").strip()
        tdate = date.fromisoformat(str(args["target_date"]).strip()) if args.get("target_date") else None
        tnote = str(args.get("target_note") or "").strip()
        existing = conn.execute(
            "SELECT id FROM council_submissions "
            "WHERE submitted_by = %s AND status = 'pending' AND LOWER(title) = LOWER(%s) "
            "ORDER BY id DESC LIMIT 1",
            (user["id"], title),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE council_submissions "
                "SET title = %s, description = %s, section = %s, recommended_motion = %s, "
                "    fiscal_impact = %s, target_date = %s, target_note = %s "
                "WHERE id = %s",
                (title, desc, sec, motion, fiscal, tdate, tnote, existing[0]),
            )
            return (
                {"ok": True, "submission_id": existing[0], "title": title, "status": "pending", "updated": True},
                {"tool": name, "summary": f"Updated agenda proposal '{title}'", "route": "/app/council"},
            )
        from ..auth import db_user_id
        actor_uid = db_user_id(user)
        row = conn.execute(
            "INSERT INTO council_submissions "
            "(submitted_by, submitted_username, title, description, section, recommended_motion, fiscal_impact, target_date, target_note, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending') RETURNING id",
            (actor_uid, username, title, desc, sec, motion, fiscal, tdate, tnote),
        ).fetchone()
        return (
            {"ok": True, "submission_id": row[0], "title": title, "status": "pending"},
            {"tool": name, "summary": f"Submitted agenda proposal '{title}'", "route": "/app/council"},
        )

    if name == "update_council_submission":
        sid = int(args["submission_id"])
        sub = conn.execute(
            "SELECT id, submitted_by, status, title FROM council_submissions WHERE id = %s FOR UPDATE",
            (sid,),
        ).fetchone()
        if not sub:
            return {"ok": False, "error": f"Submission #{sid} not found"}, None
        if not ("agendas.manage" in (user.get("permissions") or []) or "*" in (user.get("permissions") or []) or user.get("role") == "admin") and sub[1] != user.get("id"):
            return {"ok": False, "error": "You may only edit your own submissions"}, None
        if sub[2] != "pending":
            return {"ok": False, "error": "Only pending submissions can be edited"}, None
        sets: list[sql.Composable] = []
        vals: list = []
        for col in ("title", "description", "section", "recommended_motion", "fiscal_impact", "target_note"):
            if args.get(col) is not None:
                val = str(args[col]).strip()
                if col == "title" and not val:
                    return {"ok": False, "error": "Proposal title cannot be empty"}, None
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
                vals.append(val)
        if args.get("target_date") is not None:
            raw_td = str(args["target_date"]).strip()
            sets.append(sql.SQL("target_date = %s"))
            vals.append(date.fromisoformat(raw_td) if raw_td else None)
        if not sets:
            return {"ok": False, "error": "No fields provided to update"}, None
        vals.append(sid)
        conn.execute(
            sql.SQL("UPDATE council_submissions SET {} WHERE id = %s").format(sql.SQL(", ").join(sets)),
            tuple(vals),
        )
        new_title = str(args.get("title") or sub[3]).strip()
        return (
            {"ok": True, "submission_id": sid, "title": new_title, "status": "pending"},
            {"tool": name, "summary": f"Updated agenda proposal '{new_title}'", "route": "/app/council"},
        )

    if name == "decide_council_submission":
        sid = int(args["submission_id"])
        dec = str(args["decision"]).strip().lower()
        if dec not in ("accept", "decline"):
            return {"ok": False, "error": "Invalid decision. Must be 'accept' or 'decline'."}, None
        note = str(args.get("review_note") or "").strip()
        sub = conn.execute("SELECT id, title, description, section, recommended_motion, fiscal_impact, status FROM council_submissions WHERE id = %s FOR UPDATE", (sid,)).fetchone()
        if not sub:
            return {"ok": False, "error": f"Submission #{sid} not found"}, None
        if sub[6] != "pending":
            return {"ok": False, "error": f"Submission #{sid} has already been {sub[6]}"}, None
        from ..auth import db_user_id
        actor_uid = db_user_id(user)
        if dec == "decline":
            conn.execute(
                "UPDATE council_submissions SET status = 'declined', reviewed_by = %s, reviewed_username = %s, review_note = %s, reviewed_at = now() WHERE id = %s",
                (actor_uid, username, note, sid),
            )
            return (
                {"ok": True, "submission_id": sid, "status": "declined"},
                {"tool": name, "summary": f"Declined submission '{sub[1]}'", "route": "/app/council"},
            )
        ag_id = int(args["agenda_id"])
        err = _check_agenda_mutable(conn, ag_id)
        if err:
            return {"ok": False, "error": err}, None
        next_pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
        it = conn.execute(
            "INSERT INTO agenda_items (agenda_id, position, section, title, description, recommended_motion, fiscal_impact) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (ag_id, next_pos, sub[3] or "New Business", sub[1], sub[2], sub[4], sub[5]),
        ).fetchone()
        conn.execute(
            "UPDATE council_submissions SET status = 'accepted', accepted_agenda_id = %s, accepted_item_id = %s, reviewed_by = %s, reviewed_username = %s, review_note = %s, reviewed_at = now() WHERE id = %s",
            (ag_id, it[0], actor_uid, username, note, sid),
        )
        from ..agendas.helpers import _touch_agenda
        _touch_agenda(conn, ag_id)
        return (
            {"ok": True, "submission_id": sid, "status": "accepted", "agenda_id": ag_id, "item_id": it[0]},
            {"tool": name, "summary": f"Accepted submission '{sub[1]}' onto agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "archive_item_to_records":
        from ..auth import has_permission, is_demo_mode
        from ..registry import is_module_enabled
        if is_demo_mode():
            return {"ok": False, "error": "Archiving agenda items is disabled in demo mode"}, None
        if not is_module_enabled("records"):
            return {"ok": False, "error": "The 'records' module is currently disabled."}, None
        if not has_permission(user, "records.manage"):
            return {"ok": False, "error": "Insufficient permissions: records.manage required"}, None
        ag_id, item_id = int(args["agenda_id"]), int(args["item_id"])
        cat = str(args.get("category") or "Resolution").strip()
        is_public = bool(args["is_public"]) if args.get("is_public") is not None else False
        it = conn.execute(
            "SELECT i.title, i.description, a.finalized_at, a.status "
            "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
            "WHERE i.id = %s AND i.agenda_id = %s",
            (item_id, ag_id),
        ).fetchone()
        if not it:
            return {"ok": False, "error": f"Item #{item_id} not found on agenda #{ag_id}"}, None
        is_finalized = bool(it[2] is not None or str(it[3] or "").lower().startswith("finalized"))
        if is_public and not is_finalized:
            return {"ok": False, "error": "Cannot publish an unfinalized draft agenda item publicly; finalize the agenda first or set is_public=false."}, None
        import secrets
        year = datetime.now(timezone.utc).year
        tmp_doc_num = f"DOC-{year}-TMP-{secrets.token_hex(4).upper()}"
        row = conn.execute(
            "INSERT INTO repository_documents (doc_number, category, title, notes, is_public, created_by) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (tmp_doc_num, cat, it[0], it[1] or "", is_public, username),
        ).fetchone()
        dnum = f"DOC-{year}-{row[0]:04d}"
        conn.execute("UPDATE repository_documents SET doc_number = %s WHERE id = %s", (dnum, row[0]))
        return (
            {"ok": True, "doc_id": row[0], "doc_number": dnum, "title": it[0], "is_public": is_public},
            {"tool": name, "summary": f"Archived '{it[0]}' to Records ({dnum})", "route": "/app/records"},
        )

    if name == "update_inspection":
        iid = int(args["inspection_id"])
        sets, params = [], []
        if args.get("result"):
            from ..permits import INSPECTION_RESULTS
            res = str(args["result"]).strip().lower()
            res = {"pass": "passed", "fail": "failed"}.get(res, res)
            if res not in INSPECTION_RESULTS:
                return {"ok": False, "error": f"Invalid inspection result '{res}'. Must be one of: {', '.join(INSPECTION_RESULTS)}"}, None
            sets.append(sql.SQL("result = %s"))
            params.append(res)
            if res in {"passed", "failed", "partial", "cancelled"}:
                sets.append(sql.SQL("completed_at = now()"))
        if args.get("inspector") is not None:
            sets.append(sql.SQL("inspector = %s"))
            params.append(str(args["inspector"]).strip())
        if args.get("scheduled_date"):
            sets.append(sql.SQL("scheduled_date = %s"))
            params.append(date.fromisoformat(str(args["scheduled_date"]).strip()))
        if args.get("notes") is not None:
            sets.append(sql.SQL("notes = %s"))
            params.append(str(args["notes"]).strip())
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(iid)
        row = conn.execute(
            sql.SQL("UPDATE permit_inspections SET {} WHERE id = %s RETURNING id, inspection_type, result").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Inspection #{iid} not found"}, None
        return (
            {"ok": True, "inspection_id": row[0], "inspection_type": row[1], "result": row[2]},
            {"tool": name, "summary": f"Updated inspection #{row[0]} ({row[1]}: {row[2]})", "route": "/app/field-inspector"},
        )

    if name == "add_permit_fee":
        import math
        pnum = str(args["permit_number"]).strip()
        p = conn.execute("SELECT id, status FROM permits WHERE permit_number = %s FOR UPDATE", (pnum,)).fetchone()
        if not p:
            return {"ok": False, "error": f"Permit {pnum} not found"}, None
        p_status = (p[1] or "").strip().lower()
        if p_status in {"denied", "withdrawn", "expired", "closed"}:
            return {"ok": False, "error": f"Cannot modify fee ledger on a {p_status} permit"}, None
        try:
            amt = float(args["amount_dollars"])
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid amount_dollars"}, None
        if not math.isfinite(amt) or amt <= 0 or amt > 1_000_000.0:
            return {"ok": False, "error": "amount_dollars must be a finite value between $0.01 and $1,000,000"}, None
        cents = int(round(amt * 100))
        etype = str(args.get("entry_type") or "fee").strip().lower()
        if etype not in {"fee", "payment", "refund", "waiver", "adjustment"}:
            return {"ok": False, "error": f"Invalid entry_type '{etype}'"}, None
        desc = str(args["description"]).strip()
        notes = str(args.get("notes") or "").strip()
        row = conn.execute(
            "INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, recorded_by, notes) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (p[0], etype, desc, cents, username, notes),
        ).fetchone()
        from ..permits import _sync_permit_fee_totals
        _sync_permit_fee_totals(conn, p[0])
        return (
            {"ok": True, "fee_entry_id": row[0], "permit_number": pnum, "amount_cents": cents},
            {"tool": name, "summary": f"Added ${cents / 100:.2f} {etype} to {pnum}", "route": "/app/permits-review"},
        )

    if name == "send_permit_message":
        pnum = str(args["permit_number"]).strip()
        p = conn.execute("SELECT id FROM permits WHERE permit_number = %s", (pnum,)).fetchone()
        if not p:
            return {"ok": False, "error": f"Permit {pnum} not found"}, None
        body_txt = str(args["body"]).strip()
        is_int = bool(args.get("is_internal", False))
        row = conn.execute(
            "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (p[0], username, user.get("role", "admin_staff"), is_int, body_txt),
        ).fetchone()
        return (
            {"ok": True, "message_id": row[0], "permit_number": pnum},
            {"tool": name, "summary": f"Posted message on permit {pnum}", "route": "/app/permits-review"},
        )

    if name == "push_permit_to_agenda":
        from ..auth import has_permission
        from ..registry import is_module_enabled
        if not is_module_enabled("agendas"):
            return {"ok": False, "error": "The 'agendas' module is currently disabled."}, None
        if not has_permission(user, "agendas.manage"):
            return {"ok": False, "error": "Insufficient permissions: agendas.manage required"}, None
        pnum, ag_id = str(args["permit_number"]).strip(), int(args["agenda_id"])
        sec = str(args.get("section_name") or "New Business").strip() or "New Business"
        p = conn.execute("SELECT id, permit_type_name, property_address, applicant_name FROM permits WHERE permit_number = %s", (pnum,)).fetchone()
        if not p:
            return {"ok": False, "error": f"Permit {pnum} not found"}, None
        err = _check_agenda_mutable(conn, ag_id)
        if err:
            return {"ok": False, "error": err}, None
        next_pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
        title = f"{pnum}: {p[1]} — {p[2]}"
        desc = f"Applicant: {p[3] or 'N/A'}\nProperty: {p[2] or 'N/A'}"
        it = conn.execute(
            "INSERT INTO agenda_items (agenda_id, position, section, title, description) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (ag_id, next_pos, sec, title, desc),
        ).fetchone()
        from ..agendas.helpers import _touch_agenda
        _touch_agenda(conn, ag_id)
        return (
            {"ok": True, "item_id": it[0], "agenda_id": ag_id, "permit_number": pnum},
            {"tool": name, "summary": f"Pushed {pnum} onto agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
        )

    if name == "list_parcels":
        lim = max(1, min(int(args.get("limit") or 15), 30))
        q = str(args.get("search") or "").strip()
        if q:
            rows = conn.execute(
                "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels "
                "WHERE parcel_id ILIKE %s OR address ILIKE %s OR owner_name ILIKE %s ORDER BY id DESC LIMIT %s",
                (f"%{q}%", f"%{q}%", f"%{q}%", lim),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels ORDER BY id DESC LIMIT %s",
                (lim,),
            ).fetchall()
        return (
            {"ok": True, "parcels": [{"id": r[0], "parcel_id": r[1], "address": r[2], "owner_name": r[3], "zoning_district": r[4]} for r in rows]},
            None,
        )

    if name == "create_parcel":
        pid_str = str(args["parcel_id"]).strip()
        addr = str(args["address"]).strip()
        owner = str(args.get("owner_name") or "").strip()
        zoning = str(args.get("zoning_district") or "").strip()
        notes = str(args.get("notes") or "").strip()
        row = conn.execute(
            "INSERT INTO permit_parcels (parcel_id, address, owner_name, zoning_district, notes) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (pid_str, addr, owner, zoning, notes),
        ).fetchone()
        return (
            {"ok": True, "id": row[0], "parcel_id": pid_str, "address": addr},
            {"tool": name, "summary": f"Added parcel {pid_str} ({addr})", "route": "/app/permits-review"},
        )

    if name == "update_contractor_license":
        from ..blog_utils import validate_optional_email
        from ..permits.models import CONTRACTOR_STATUSES
        cid = args.get("contractor_id")
        lnum = str(args.get("license_number") or "").strip()
        where = sql.SQL("id = %s") if cid is not None else sql.SQL("LOWER(license_number) = LOWER(%s)")
        key_val = int(cid) if cid is not None else lnum
        sets, params = [], []
        if args.get("status") is not None:
            cstat = str(args["status"]).strip().lower()
            if cstat not in CONTRACTOR_STATUSES:
                return {"ok": False, "error": f"Invalid status '{cstat}'. Must be one of: {', '.join(CONTRACTOR_STATUSES)}"}, None
            sets.append(sql.SQL("status = %s"))
            params.append(cstat)
        if args.get("email") is not None:
            try:
                clean_email = validate_optional_email(str(args["email"]))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}, None
            sets.append(sql.SQL("email = %s"))
            params.append(clean_email)
        if args.get("phone") is not None:
            sets.append(sql.SQL("phone = %s"))
            params.append(str(args["phone"]).strip())
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(key_val)
        row = conn.execute(
            sql.SQL("UPDATE contractor_licenses SET {} WHERE {} RETURNING id, business_name, license_number, status").format(
                sql.SQL(", ").join(sets), where
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Contractor license not found"}, None
        return (
            {"ok": True, "contractor_id": row[0], "business_name": row[1], "license_number": row[2], "status": row[3]},
            {"tool": name, "summary": f"Updated contractor {row[1]} ({row[3]})", "route": "/app/contractors"},
        )

    if name == "create_compliance_program":
        ptype = str(args["program_type"]).strip()
        addr = str(args["property_address"]).strip()
        owner = str(args.get("owner_name") or "").strip()
        cycle = max(1, int(args.get("cycle_months") or 12))
        next_dt = date.fromisoformat(str(args["next_inspection_date"]).strip()) if args.get("next_inspection_date") else None
        notes = str(args.get("notes") or "").strip()
        row = conn.execute(
            "INSERT INTO recurring_compliance_programs (program_type, property_address, owner_name, cycle_months, next_inspection_date, status, notes) "
            "VALUES (%s, %s, %s, %s, %s, 'active', %s) RETURNING id",
            (ptype, addr, owner, cycle, next_dt, notes),
        ).fetchone()
        return (
            {"ok": True, "program_id": row[0], "program_type": ptype, "property_address": addr},
            {"tool": name, "summary": f"Created {ptype} compliance program at {addr}", "route": "/app/compliance-programs"},
        )

    if name == "record_compliance_inspection":
        from datetime import timedelta
        from ..permits.compliance import _add_months
        pid = int(args["program_id"])
        res = str(args.get("result") or "").strip().lower()
        res = {"pass": "passed", "fail": "failed"}.get(res, res)
        if res not in ("passed", "failed", "conditional"):
            return {"ok": False, "error": f"Invalid inspection result '{res}'. Must be passed, failed, or conditional"}, None
        insp = str(args.get("inspector") or username).strip()
        notes = str(args.get("notes") or "").strip()
        cur = conn.execute(
            "SELECT cycle_months, certificate_number, status FROM recurring_compliance_programs WHERE id = %s",
            (pid,),
        ).fetchone()
        if not cur:
            return {"ok": False, "error": f"Compliance program #{pid} not found"}, None
        insp_d = date.today()
        cycle_months = cur[0] or 12
        next_d = _add_months(insp_d, cycle_months) if res == "passed" else (insp_d + timedelta(days=30))
        next_status = "active" if res == "passed" else ("non_compliant" if res == "failed" else cur[2])
        cert_no = cur[1] or (f"CMP-{insp_d.year}-{pid:04d}" if res == "passed" else "")
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET last_inspected_date = %s, next_inspection_date = %s, "
            "last_result = %s, inspector = %s, status = %s, certificate_number = %s, "
            "notes = COALESCE(NULLIF(%s, ''), notes), updated_at = now() "
            "WHERE id = %s RETURNING id, program_type, property_address",
            (insp_d, next_d, res, insp, next_status, cert_no, notes, pid),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Compliance program #{pid} not found"}, None
        return (
            {"ok": True, "program_id": row[0], "result": res, "status": next_status, "next_inspection_date": next_d.isoformat()},
            {"tool": name, "summary": f"Recorded {res} on {row[1]} ({row[2]})", "route": "/app/compliance-programs"},
        )

    if name == "update_complaint":
        from ..complaints import VALID_STATUSES
        from ..complaints.schema import VALID_ENFORCEMENT_STAGES
        cnum = str(args["complaint_number"]).strip()
        sets, params = [sql.SQL("updated_at = now()")], []
        st = None
        if args.get("status") is not None:
            st = str(args["status"]).strip().lower()
            if st not in VALID_STATUSES:
                return {"ok": False, "error": f"Invalid status '{st}'. Must be one of: {', '.join(sorted(VALID_STATUSES))}"}, None
            sets.append(sql.SQL("status = %s"))
            params.append(st)
        if args.get("enforcement_stage") is not None:
            estage = str(args["enforcement_stage"]).strip().lower()
            if estage not in VALID_ENFORCEMENT_STAGES:
                return {"ok": False, "error": f"Invalid enforcement_stage '{estage}'. Must be one of: {', '.join(sorted(VALID_ENFORCEMENT_STAGES))}"}, None
            sets.append(sql.SQL("enforcement_stage = %s"))
            params.append(estage)
        for k in ("assigned_to", "investigation_report", "final_resolution"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if st in {"resolved", "dismissed"}:
            sets.append(sql.SQL("resolved_at = now()"))
        params.append(cnum)
        row = conn.execute(
            sql.SQL("UPDATE complaints SET {} WHERE complaint_number = %s RETURNING id, complaint_number, status").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Complaint {cnum} not found"}, None
        return (
            {"ok": True, "complaint_id": row[0], "complaint_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Updated complaint {row[1]} ({row[2]})", "route": "/app/complaints-manage"},
        )

    if name == "update_work_order":
        from ..complaints.public import WO_PRIORITIES, WO_STATUSES
        wnum = str(args["work_order_number"]).strip()
        sets, params = [sql.SQL("updated_at = now()")], []
        wo_status = None
        if args.get("status") is not None:
            wo_status = str(args["status"]).strip().lower()
            if wo_status not in WO_STATUSES:
                return {"ok": False, "error": f"Invalid status '{wo_status}'. Must be one of: {', '.join(WO_STATUSES)}"}, None
            sets.append(sql.SQL("status = %s"))
            params.append(wo_status)
        if args.get("priority") is not None:
            wo_prio = str(args["priority"]).strip().lower()
            if wo_prio not in WO_PRIORITIES:
                return {"ok": False, "error": f"Invalid priority '{wo_prio}'. Must be one of: {', '.join(WO_PRIORITIES)}"}, None
            sets.append(sql.SQL("priority = %s"))
            params.append(wo_prio)
        for k in ("assigned_crew", "completion_notes"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if wo_status == "completed":
            sets.append(sql.SQL("completed_at = now()"))
        params.append(wnum)
        row = conn.execute(
            sql.SQL("UPDATE public_works_orders SET {} WHERE work_order_number = %s RETURNING id, work_order_number, status").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Work order {wnum} not found"}, None
        return (
            {"ok": True, "work_order_id": row[0], "work_order_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Updated work order {row[1]} ({row[2]})", "route": "/app/complaints-manage"},
        )

    if name == "update_foia_request":
        from ..records import FOIA_STATUSES
        rnum = str(args["request_number"]).strip()
        sets, params = [sql.SQL("updated_at = now()")], []
        foia_status = None
        if args.get("status") is not None:
            foia_status = str(args["status"]).strip().lower()
            if foia_status not in FOIA_STATUSES:
                return {"ok": False, "error": f"Invalid status '{foia_status}'. Must be one of: {', '.join(FOIA_STATUSES)}"}, None
            sets.append(sql.SQL("status = %s"))
            params.append(foia_status)
        for k in ("assigned_to", "response_notes"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        fee_val = args.get("fee_estimate") if args.get("fee_estimate") is not None else args.get("estimated_fee")
        if fee_val is not None:
            sets.append(sql.SQL("fee_estimate = %s"))
            params.append(str(fee_val).strip())
        if foia_status in {"fulfilled", "denied"}:
            sets.append(sql.SQL("fulfilled_at = now()"))
        params.append(rnum)
        row = conn.execute(
            sql.SQL("UPDATE public_records_requests SET {} WHERE request_number = %s RETURNING id, request_number, status").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"FOIA request {rnum} not found"}, None
        return (
            {"ok": True, "request_id": row[0], "request_number": row[1], "status": row[2]},
            {"tool": name, "summary": f"Updated FOIA {row[1]} ({row[2]})", "route": "/app/records"},
        )

    if name == "update_public_record":
        did = int(args["doc_id"])
        sets, params = [sql.SQL("updated_at = now()")], []
        for k in ("title", "category", "notes"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("is_public") is not None:
            sets.append(sql.SQL("is_public = %s"))
            params.append(bool(args["is_public"]))
        params.append(did)
        row = conn.execute(
            sql.SQL("UPDATE repository_documents SET {} WHERE id = %s RETURNING id, doc_number, title").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Public record #{did} not found"}, None
        return (
            {"ok": True, "doc_id": row[0], "doc_number": row[1], "title": row[2]},
            {"tool": name, "summary": f"Updated record {row[1]} ('{row[2]}')", "route": "/app/records"},
        )

    if name == "create_code_chapter":
        prefix = str(args["code_prefix"]).strip()
        title = str(args["title"]).strip()
        desc = str(args.get("description") or "").strip()
        is_pub = bool(args.get("is_published", True))
        next_sort = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_chapters").fetchone()[0]
        row = conn.execute(
            "INSERT INTO code_chapters (code_prefix, title, description, sort_order, is_published) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (prefix, title, desc, next_sort, is_pub),
        ).fetchone()
        return (
            {"ok": True, "chapter_id": row[0], "code_prefix": prefix, "title": title},
            {"tool": name, "summary": f"Created code chapter {prefix}: {title}", "route": "/app/codification"},
        )

    if name == "create_code_section":
        cid = int(args["chapter_id"])
        snum = str(args["section_number"]).strip()
        title = str(args["title"]).strip()
        body_txt = str(args["body"]).strip()
        summary = str(args.get("summary") or "").strip()
        ord_ref = str(args.get("ordinance_ref") or "").strip()
        is_pub = bool(args.get("is_published", True))
        if not conn.execute("SELECT 1 FROM code_chapters WHERE id = %s", (cid,)).fetchone():
            return {"ok": False, "error": f"Code chapter #{cid} not found"}, None
        next_sort = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_sections WHERE chapter_id = %s", (cid,)).fetchone()[0]
        row = conn.execute(
            "INSERT INTO code_sections (chapter_id, node_type, section_number, title, summary, body, ordinance_ref, sort_order, is_published) "
            "VALUES (%s, 'section', %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (cid, snum, title, summary, body_txt, ord_ref, next_sort, is_pub),
        ).fetchone()
        return (
            {"ok": True, "section_id": row[0], "section_number": snum, "title": title},
            {"tool": name, "summary": f"Created code section {snum}: {title}", "route": "/app/codification"},
        )

    if name == "update_code_section":
        sid = args.get("section_id")
        snum = str(args.get("section_number") or "").strip()
        if sid is None and not snum:
            return {"ok": False, "error": "Either section_id or section_number is required"}, None
        if sid is not None:
            matches = conn.execute(
                "SELECT id, section_number, title, body, ordinance_ref, effective_date "
                "FROM code_sections WHERE id = %s",
                (int(sid),),
            ).fetchall()
        else:
            matches = conn.execute(
                "SELECT id, section_number, title, body, ordinance_ref, effective_date "
                "FROM code_sections WHERE LOWER(section_number) = LOWER(%s) LIMIT 2",
                (snum,),
            ).fetchall()
        if not matches:
            return {"ok": False, "error": "Code section not found"}, None
        if len(matches) > 1:
            return {"ok": False, "error": f"Multiple code sections match '{snum}'; specify section_id"}, None
        target_id, _, _, prev_body, prev_ord, prev_eff = matches[0]
        sets, params = [sql.SQL("updated_at = now()")], []
        for k in ("title", "body", "summary", "ordinance_ref"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("is_published") is not None:
            sets.append(sql.SQL("is_published = %s"))
            params.append(bool(args["is_published"]))
        params.append(target_id)
        row = conn.execute(
            sql.SQL(
                "UPDATE code_sections SET {} WHERE id = %s "
                "RETURNING id, section_number, title, body, ordinance_ref, effective_date"
            ).format(sql.SQL(", ").join(sets)),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Code section not found"}, None
        if any(args.get(k) is not None for k in ("body", "title", "ordinance_ref")):
            conn.execute(
                "INSERT INTO code_revisions "
                "(section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    target_id,
                    row[4] if row[4] is not None else (prev_ord or ""),
                    row[5] if row[5] is not None else (prev_eff or ""),
                    "Section updated via AI assistant",
                    prev_body or "",
                    row[3] if row[3] is not None else (prev_body or ""),
                    username,
                ),
            )
        return (
            {"ok": True, "section_id": row[0], "section_number": row[1], "title": row[2]},
            {"tool": name, "summary": f"Updated code section {row[1]}: {row[2]}", "route": "/app/codification"},
        )

    if name == "update_calendar_event":
        eid = int(args["event_id"])
        sets, params = [], []
        for k in ("title", "start_time", "location", "description"):
            if args.get(k) is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(k)))
                params.append(str(args[k]).strip())
        if args.get("event_date"):
            sets.append(sql.SQL("event_date = %s"))
            params.append(date.fromisoformat(str(args["event_date"]).strip()))
        if args.get("is_public") is not None:
            sets.append(sql.SQL("is_public = %s"))
            params.append(bool(args["is_public"]))
        if not sets:
            return {"ok": False, "error": "No fields provided"}, None
        params.append(eid)
        row = conn.execute(
            sql.SQL("UPDATE calendar_events SET {} WHERE id = %s RETURNING id, title, event_date").format(
                sql.SQL(", ").join(sets)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"Calendar event #{eid} not found"}, None
        return (
            {"ok": True, "event_id": row[0], "title": row[1], "event_date": row[2].isoformat()},
            {"tool": name, "summary": f"Updated calendar event '{row[1]}'", "route": "/app/calendar-manage"},
        )


    return None
