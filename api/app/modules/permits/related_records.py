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

"""What hangs off a set of permits, each read in one query and grouped by permit."""

from datetime import date

from ...values.dates import day_text
from ...people.public_names import STAFF_BYLINE, names_for_public
from ...db.rows import Conn
from ...text.stand_ins import same_person
from .fees.totals import ListedFee
from .inspections.visit_rules import state_words, visit_state
from .review.agencies import approval_state
from .review.conditions import condition_state


_ANOTHER_APPLICANTS_PERMIT = {
    "permit_number": "Another applicant's permit",
    "permit_type_name": "details hidden",
    "permit_use_name": "",
    "property_address": "",
    "project_name": "",
}


def revoked_renewals(conn: Conn, ids: list[int]) -> set[int]:
    """Those of these permits that have a renewal that was revoked."""
    rows = conn.execute(
        "SELECT renewed_from_id FROM permits WHERE renewed_from_id = ANY(%s) AND status = 'revoked'", (ids,)
    ).fetchall()
    return {r["renewed_from_id"] for r in rows}


def links_by_permit(conn: Conn, ids: list[int], include_internal: bool, owners: set[int]) -> dict[int, list[dict]]:
    link_rows = conn.execute(
        "SELECT l.id, l.source_permit_id, l.target_permit_id, l.link_type, l.notes, "
        "       sp.permit_number AS source_permit_number, sp.permit_type_name AS source_permit_type_name, "
        "       sp.permit_use_name AS source_permit_use_name, sp.status AS source_status, "
        "       sp.property_address AS source_property_address, sp.project_name AS source_project_name, "
        "       sp.applicant_user_id AS source_owner, tp.applicant_user_id AS target_owner, "
        "       tp.permit_number AS target_permit_number, tp.permit_type_name AS target_permit_type_name, "
        "       tp.permit_use_name AS target_permit_use_name, tp.status AS target_status, "
        "       tp.property_address AS target_property_address, tp.project_name AS target_project_name "
        "FROM permit_links l "
        "JOIN permits sp ON sp.id = l.source_permit_id "
        "JOIN permits tp ON tp.id = l.target_permit_id "
        "WHERE l.source_permit_id = ANY(%s) OR l.target_permit_id = ANY(%s) "
        "ORDER BY l.id ASC",
        (ids, ids),
    ).fetchall()
    links_by_permit: dict[int, list[dict]] = {}
    id_set = set(ids)
    for lr in link_rows:
        lid, src_id, tgt_id, ltype, notes = lr["id"], lr["source_permit_id"], lr["target_permit_id"], lr["link_type"], lr["notes"]
        if src_id in id_set:
            links_by_permit.setdefault(src_id, []).append({
                "link_id": lid,
                "permit_id": tgt_id,
                "permit_number": lr["target_permit_number"],
                "permit_type_name": lr["target_permit_type_name"],
                "permit_use_name": lr["target_permit_use_name"],
                "status": lr["target_status"],
                "property_address": lr["target_property_address"],
                "project_name": lr["target_project_name"],
                "owner": lr["target_owner"],
                "direction": "enables" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
        if tgt_id in id_set:
            links_by_permit.setdefault(tgt_id, []).append({
                "link_id": lid,
                "permit_id": src_id,
                "permit_number": lr["source_permit_number"],
                "permit_type_name": lr["source_permit_type_name"],
                "permit_use_name": lr["source_permit_use_name"],
                "status": lr["source_status"],
                "property_address": lr["source_property_address"],
                "project_name": lr["source_project_name"],
                "owner": lr["source_owner"],
                "direction": "prerequisite" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
    for links in links_by_permit.values():
        for link in links:
            owner = link.pop("owner")
            if include_internal:
                continue
            link["notes"] = ""
            # The link and its status stay, so an unmet prerequisite still blocks and can be explained.
            if owner not in owners:
                link.update(_ANOTHER_APPLICANTS_PERMIT)
    return links_by_permit


def listed_fees_by_use(conn: Conn, use_ids: list[int]) -> dict[int, str]:
    """What each catalog item says it costs, in words. Blank for one that is free or says nothing."""
    # harmless: the fee is looked up by item id, so reading more items changes nothing
    rows = conn.execute("SELECT id, fee_amount_cents, fee_is_yearly, fee_note FROM permit_uses WHERE id = ANY(%s)", (use_ids,)).fetchall()
    return {r["id"]: ListedFee.of(r).in_words(r["fee_note"]) if r["fee_amount_cents"] != 0 else "" for r in rows}


def checklists_by_use(conn: Conn, use_ids: list[int]) -> dict[int, list[dict]]:
    """For each catalog item, every document it asks for. `word` is set on the three built-in ones."""
    if not use_ids:
        return {}
    rows = conn.execute(
        "SELECT id, requires_plans, requires_coi, requires_survey, extra_documents FROM permit_uses WHERE id = ANY(%s)",
        (use_ids,),
    ).fetchall()
    built_in = (
        ("requires_plans", "Design Plans", "plan"),
        ("requires_coi", "Certificate of Insurance", "insurance"),
        ("requires_survey", "Land Survey / Photos", "survey"),
    )
    return {
        r["id"]: [{"name": name, "word": word, "required": True, "note": ""} for column, name, word in built_in if r[column]]
        + [{**extra, "word": ""} for extra in r["extra_documents"]]
        for r in rows
    }


def documents_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Documents, by permit."""
    doc_rows = conn.execute(
        "SELECT id, permit_id, doc_category, title, filename, content_type, "
        "       size_bytes, uploaded_by, created_at, inspection_id, checklist_item, revision_round, is_superseded "
        "FROM permit_documents WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    docs_by_permit: dict[int, list[dict]] = {}
    for d in doc_rows:
        docs_by_permit.setdefault(d["permit_id"], []).append({
            "id": d["id"],
            "permit_id": d["permit_id"],
            "doc_category": d["doc_category"],
            "title": d["title"],
            "filename": d["filename"],
            "content_type": d["content_type"],
            "size_bytes": d["size_bytes"],
            "uploaded_by": d["uploaded_by"],
            "created_at": d["created_at"].isoformat() if d["created_at"] else None,
            "inspection_id": d["inspection_id"],
            "checklist_item": d["checklist_item"],
            "revision_round": d["revision_round"] if d["revision_round"] is not None else 1,
            "is_superseded": bool(d["is_superseded"]),
        })
    return docs_by_permit


def without_sign_in_names(conn: Conn, permits: list[dict]) -> None:
    """Call staff by their names in permits an applicant reads. The applicant's own sign-in name stays: it marks what is theirs."""
    places = [
        (permit, row, key)
        for permit in permits
        for rows, key in (
            ([permit], "as_built_approved_by"), (permit["documents"], "uploaded_by"), (permit["messages"], "sender_username"),
        )
        for row in rows
        if row[key] and not same_person(row[key], permit["applicant_username"])
    ]
    visits = [visit for permit in permits for visit in permit["inspections"] if visit["inspector"]]
    names = names_for_public(conn, [row[key] for _, row, key in places] + [visit["inspector"] for visit in visits])
    for _, row, key in places:
        row[key] = names.get(row[key].strip().lower(), STAFF_BYLINE)
    for visit in visits:  # may also be the name of somebody without an account
        visit["inspector"] = names.get(visit["inspector"].strip().lower(), visit["inspector"])


def workflow_steps_by_permit(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Review steps, by permit."""
    wf_rows = conn.execute(
        "SELECT id, permit_id, step_name, department, assigned_to, status, notes, completed_at, created_at "
        "FROM permit_workflow_steps WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    wf_by_permit: dict[int, list[dict]] = {}
    for w in wf_rows:
        wf_by_permit.setdefault(w["permit_id"], []).append({
            "id": w["id"],
            "permit_id": w["permit_id"],
            "step_name": w["step_name"],
            "department": w["department"],
            "assigned_to": w["assigned_to"] if include_internal else "",
            "status": w["status"],
            "notes": w["notes"] if include_internal else "",
            "completed_at": w["completed_at"].isoformat() if w["completed_at"] else None,
            "created_at": w["created_at"].isoformat() if w["created_at"] else None,
        })
    return wf_by_permit


def agency_approvals_by_permit(conn: Conn, ids: list[int], today: date) -> dict[int, list[dict]]:
    """What other agencies must approve or have approved, by permit."""
    rows = conn.execute(
        "SELECT id, permit_id, agency, is_required, received_on, approval_number, expires_on "
        "FROM permit_agency_approvals WHERE permit_id = ANY(%s) ORDER BY id ASC",  # harmless: rows are grouped by permit and only the asked permits are read out, so more rows change nothing
        (ids,),
    ).fetchall()
    found: dict[int, list[dict]] = {}
    for r in rows:
        found.setdefault(r["permit_id"], []).append({
            "id": r["id"],
            "agency": r["agency"],
            "is_required": r["is_required"],
            "received_on": day_text(r["received_on"]),
            "approval_number": r["approval_number"],
            "expires_on": day_text(r["expires_on"]),
            "state": approval_state(r, today),
        })
    return found


def conditions_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Conditions and documents to record, by permit."""
    rows = conn.execute(
        "SELECT id, permit_id, kind, description, hold_step, met_on, document_number "
        "FROM permit_conditions WHERE permit_id = ANY(%s) ORDER BY id ASC",  # harmless: rows are grouped by permit and only the asked permits are read out, so more rows change nothing
        (ids,),
    ).fetchall()
    found: dict[int, list[dict]] = {}
    for r in rows:
        found.setdefault(r["permit_id"], []).append({
            **{name: r[name] for name in ("id", "kind", "description", "hold_step", "document_number")},
            "met_on": day_text(r["met_on"]),
            "state": condition_state(r),
        })
    return found


def occupancy_uses(conn: Conn, use_ids: list[int]) -> set[int]:
    """The permit items whose certificate is one of occupancy."""
    rows = conn.execute("SELECT id FROM permit_uses WHERE id = ANY(%s) AND gives_occupancy", (use_ids,)).fetchall()
    return {r["id"] for r in rows}


def inspections_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Inspections, by permit."""
    insp_rows = conn.execute(
        "SELECT id, permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, signature_data, signed_by, completed_at, created_at, awaiting_confirmation "
        "FROM permit_inspections WHERE permit_id = ANY(%s) ORDER BY id ASC",  # harmless: rows are grouped by permit and only the asked permits are read out, so more rows change nothing
        (ids,),
    ).fetchall()
    insp_by_permit: dict[int, list[dict]] = {}
    for ins in insp_rows:
        insp_by_permit.setdefault(ins["permit_id"], []).append({
            "id": ins["id"],
            "permit_id": ins["permit_id"],
            "inspection_type": ins["inspection_type"],
            "scheduled_date": day_text(ins["scheduled_date"]),
            "requested_window": ins["requested_window"] or "",
            "inspector": ins["inspector"],
            "result": ins["result"],
            "state": visit_state(ins),
            "state_words": state_words(ins),
            "notes": ins["notes"],
            "checklist": ins["checklist"] if isinstance(ins["checklist"], list) else [],
            "signature_data": ins["signature_data"] or "",
            "signed_by": ins["signed_by"] or "",
            "completed_at": ins["completed_at"].isoformat() if ins["completed_at"] else None,
            "created_at": ins["created_at"].isoformat() if ins["created_at"] else None,
        })
    return insp_by_permit


def messages_by_permit(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Messages the reader may see, by permit."""
    msg_rows = conn.execute(
        "SELECT id, permit_id, sender_username, sender_role, is_internal, body, created_at "
        "FROM permit_messages WHERE permit_id = ANY(%s) ORDER BY id ASC",  # harmless: rows are grouped by permit and only the asked permits are read out, so more rows change nothing
        (ids,),
    ).fetchall()
    msgs_by_permit: dict[int, list[dict]] = {}
    for m in msg_rows:
        if m["is_internal"] and not include_internal:
            continue
        msgs_by_permit.setdefault(m["permit_id"], []).append({
            "id": m["id"],
            "permit_id": m["permit_id"],
            "sender_username": m["sender_username"],
            "sender_role": m["sender_role"],
            "is_internal": bool(m["is_internal"]),
            "body": m["body"],
            "created_at": m["created_at"].isoformat() if m["created_at"] else None,
        })
    return msgs_by_permit


def activity_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Activity log entries, by permit."""
    log_rows = conn.execute(
        "SELECT id, permit_id, action, actor_username, note, created_at "
        "FROM permit_activity_log WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    logs_by_permit: dict[int, list[dict]] = {}
    for l in log_rows:
        logs_by_permit.setdefault(l["permit_id"], []).append({
            "id": l["id"],
            "action": l["action"],
            "actor": l["actor_username"],
            "note": l["note"],
            "created_at": l["created_at"].isoformat() if l["created_at"] else None,
        })
    return logs_by_permit


def fees_by_permit(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Fee ledger entries, by permit."""
    fee_rows = conn.execute(
        "SELECT id, permit_id, entry_type, description, amount_cents, payment_method, "
        "       reference_number, recorded_by, notes, category, status, invoice_ref, invoice_date, paid_at, created_at, paid_fee_id "
        "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",  # harmless: rows are grouped by permit and only the asked permits are read out, so more rows change nothing
        (ids,),
    ).fetchall()
    fees_by_permit: dict[int, list[dict]] = {}
    for fe in fee_rows:
        fees_by_permit.setdefault(fe["permit_id"], []).append({
            "id": fe["id"],
            "permit_id": fe["permit_id"],
            "entry_type": fe["entry_type"],
            "description": fe["description"],
            "amount_cents": fe["amount_cents"],
            "payment_method": fe["payment_method"] or "",
            "reference_number": fe["reference_number"] or "",
            "recorded_by": (fe["recorded_by"] or "") if include_internal else "",
            "notes": (fe["notes"] or "") if include_internal else "",
            "category": fe["category"] or "other",
            "status": fe["status"] or "unpaid",
            "invoice_ref": fe["invoice_ref"] or "",
            "invoice_date": fe["invoice_date"].isoformat() if fe["invoice_date"] else None,
            "paid_fee_id": fe["paid_fee_id"],
            "paid_at": fe["paid_at"].isoformat() if fe["paid_at"] else None,
            "created_at": fe["created_at"].isoformat() if fe["created_at"] else None,
        })
    return fees_by_permit


def watchers_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Active staff watching each permit."""
    watchers_by_permit: dict[int, list[dict]] = {}
    w_rows = conn.execute(
        "SELECT pw.permit_id, u.id, u.username, u.role, u.email "
        "FROM permit_watchers pw "
        "JOIN users u ON u.id = pw.user_id "
        "WHERE pw.permit_id = ANY(%s) AND u.is_active = TRUE "
        "ORDER BY u.username ASC",
        (ids,),
    ).fetchall()
    for w in w_rows:
        watchers_by_permit.setdefault(w["permit_id"], []).append({
            "user_id": w["id"],
            "username": w["username"],
            "role": w["role"],
            "email": w["email"] or "",
        })
    return watchers_by_permit


def type_settings_by_id(conn: Conn, type_ids: list[int]) -> dict[int, dict]:
    """The as-built and contractor settings and the days to decide of these permit types."""
    if not type_ids:
        return {}
    type_meta: dict[int, dict] = {}
    t_meta_rows = conn.execute(
        "SELECT id, requires_as_built, as_built_criteria, as_built_requirements_text, as_built_approver_role, contractor_registration, "
        "       decision_days, decision_days_extended "
        "FROM permit_types WHERE id = ANY(%s)",
        (type_ids,),
    ).fetchall()
    for tm in t_meta_rows:
        type_meta[tm["id"]] = {
            "requires_as_built": bool(tm["requires_as_built"]),
            "as_built_criteria": tm["as_built_criteria"],
            "as_built_requirements_text": tm["as_built_requirements_text"] or "",
            "as_built_approver_role": tm["as_built_approver_role"] or "city_engineer",
            "contractor_registration": tm["contractor_registration"],
            "decision_days": tm["decision_days"],
            "decision_days_extended": tm["decision_days_extended"],
        }
    return type_meta
