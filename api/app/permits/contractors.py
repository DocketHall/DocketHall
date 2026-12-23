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

"""Contractor licences, insurance and their link to a permit."""
from datetime import date, timedelta
from fastapi import HTTPException
from psycopg import sql

from ..civic_time import city_today

def _contractors_with_insurance(conn, contractor_ids: list[int]) -> set[int]:
    if not contractor_ids:
        return set()
    rows = conn.execute(
        "SELECT id FROM contractor_licenses WHERE id = ANY(%s) AND coi_object_key <> ''", (contractor_ids,)
    ).fetchall()
    return {r[0] for r in rows}


# ------------------------------------------------------------------ contractor & business licensing + compliance gate

_CONTRACTOR_COLS = (
    "id, license_number, business_name, license_type, contact_name, email, phone, address, "
    "license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
    "bond_amount, bond_expires_at, status, notes, created_at, updated_at, "
    "coi_filename, coi_content_type, coi_size_bytes, coi_object_key"
)


def _row_to_contractor(r, today: date) -> dict:
    issues: list[str] = []
    status = r[14] or "active"
    lic_exp = r[8]
    ins_exp = r[11]
    bond_exp = r[13]
    if status != "active":
        issues.append(f"License status is '{status}'")
    if lic_exp is not None and lic_exp < today:
        issues.append(f"License expired on {lic_exp.isoformat()}")
    if ins_exp is not None and ins_exp < today:
        issues.append(f"Liability insurance expired on {ins_exp.isoformat()}")
    if bond_exp is not None and bond_exp < today:
        issues.append(f"Surety bond expired on {bond_exp.isoformat()}")
    expiring_soon = False
    for d in (lic_exp, ins_exp, bond_exp):
        if d is not None and today <= d <= today + timedelta(days=30):
            expiring_soon = True
    coi_filename = r[18] if len(r) > 18 and r[18] else ""
    coi_content_type = r[19] if len(r) > 19 and r[19] else ""
    coi_size_bytes = int(r[20]) if len(r) > 20 and r[20] else 0
    coi_object_key = r[21] if len(r) > 21 and r[21] else ""
    return {
        "id": r[0],
        "license_number": r[1],
        "business_name": r[2],
        "license_type": r[3],
        "contact_name": r[4],
        "email": r[5],
        "phone": r[6],
        "address": r[7],
        "license_expires_at": lic_exp.isoformat() if lic_exp else "",
        "insurance_carrier": r[9],
        "insurance_policy_no": r[10],
        "insurance_expires_at": ins_exp.isoformat() if ins_exp else "",
        "bond_amount": r[12],
        "bond_expires_at": bond_exp.isoformat() if bond_exp else "",
        "status": status,
        "notes": r[15],
        "coi_filename": coi_filename,
        "coi_content_type": coi_content_type,
        "coi_size_bytes": coi_size_bytes,
        "coi_on_file": bool(coi_object_key),
        "documents": [],
        "compliant": len(issues) == 0,
        "expiring_soon": expiring_soon,
        "compliance_issues": issues,
        "created_at": r[16].isoformat() if r[16] else None,
        "updated_at": r[17].isoformat() if r[17] else None,
    }


def _check_contractor_compliance(
    conn,
    license_number: str = "",
    contractor_id: int | None = None,
    *,
    include_private: bool = True,
) -> dict:
    lic = (license_number or "").strip()
    if contractor_id is not None:
        row = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(
                sql.SQL(_CONTRACTOR_COLS)
            ),
            (contractor_id,),
        ).fetchone()
    elif lic:
        row = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)").format(
                sql.SQL(_CONTRACTOR_COLS)
            ),
            (lic,),
        ).fetchone()
    else:
        return {"matched": False, "compliant": True, "issues": [], "contractor": None}
    if not row:
        return {
            "matched": False,
            "compliant": True,
            "issues": [],
            "message": "Not found in local city contractor registry (will be verified by staff during review).",
            "contractor": None,
        }
    c = _row_to_contractor(row, city_today(conn))
    if include_private:
        _attach_contractor_documents(conn, [c])
        contractor_out = c
    else:
        contractor_out = {
            "id": c["id"],
            "license_number": c["license_number"],
            "business_name": c["business_name"],
            "license_type": c["license_type"],
            "status": c["status"],
            "coi_on_file": c["coi_on_file"],
            "compliant": c["compliant"],
            "expiring_soon": c["expiring_soon"],
            "compliance_issues": c["compliance_issues"],
        }
    return {
        "matched": True,
        "compliant": c["compliant"],
        "issues": c["compliance_issues"],
        "contractor": contractor_out,
    }


def _resolve_contractor_link(
    conn,
    contractor_id: int | None,
    contractor_name: str,
    contractor_license: str,
) -> tuple[int | None, str, str]:
    """Resolve contractor_id. A matched registration supplies the name and license, so a permit always
    shows the contractor whose license and insurance are checked."""
    name = (contractor_name or "").strip()
    lic = (contractor_license or "").strip()
    if contractor_id is not None:
        row = conn.execute(
            "SELECT id, business_name, license_number FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Selected contractor registration not found")
        return row[0], (row[1] or "").strip() or name, (row[2] or "").strip() or lic
    if lic:
        row = conn.execute(
            "SELECT id, business_name, license_number FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if row:
            return row[0], (row[1] or "").strip() or name, (row[2] or "").strip() or lic
    return None, name, lic


def _next_contractor_link(conn, body, cur: dict) -> tuple[int | None, str, str]:
    """Contractor link after an edit that may send any of contractor_id, _name, and _license.

    A contractor_id of 0 or null unlinks; changing only the license looks the contractor up again.
    """
    cur_link = (cur.get("contractor_id"), cur.get("contractor_name") or "", cur.get("contractor_license") or "")
    name = body.contractor_name.strip() if body.contractor_name is not None else None
    lic = body.contractor_license.strip() if body.contractor_license is not None else None
    if "contractor_id" in body.model_fields_set:
        if body.contractor_id == 0:
            return None, name or "", lic or ""
        if body.contractor_id is None:
            return _resolve_contractor_link(conn, None, name or "", lic or "")
        if body.contractor_id != cur_link[0]:
            return _resolve_contractor_link(conn, body.contractor_id, name or "", lic or "")
    elif name is None and lic is None:
        return cur_link
    elif name == "" and lic == "":
        return None, "", ""
    next_name = cur_link[1] if name is None else name
    if lic is not None and lic.lower() != cur_link[2].lower() and "contractor_id" not in body.model_fields_set:
        return _resolve_contractor_link(conn, None, next_name, lic)
    if cur_link[0] is None:
        return _resolve_contractor_link(conn, None, next_name, cur_link[2] if lic is None else lic)
    return _resolve_contractor_link(conn, cur_link[0], next_name, cur_link[2] if lic is None else lic)


def _attach_contractor_documents(conn, contractors: list[dict]) -> list[dict]:
    if not contractors:
        return contractors
    cids = [c["id"] for c in contractors]
    rows = conn.execute(
        "SELECT id, contractor_id, doc_category, title, filename, content_type, size_bytes, "
        "uploaded_by, revision_round, is_superseded, created_at "
        "FROM contractor_documents WHERE contractor_id = ANY(%s) ORDER BY id ASC",
        (cids,),
    ).fetchall()
    by_cid: dict[int, list[dict]] = {}
    for d in rows:
        by_cid.setdefault(d[1], []).append({
            "id": d[0],
            "contractor_id": d[1],
            "doc_category": d[2],
            "title": d[3],
            "filename": d[4],
            "content_type": d[5],
            "size_bytes": d[6],
            "uploaded_by": d[7],
            "revision_round": d[8] if d[8] is not None else 1,
            "is_superseded": bool(d[9]),
            "created_at": d[10].isoformat() if d[10] else None,
        })
    for c in contractors:
        c["documents"] = by_cid.get(c["id"], [])
    return contractors


def _sync_contractor_active_coi(conn, contractor_id: int) -> None:
    active = conn.execute(
        "SELECT filename, content_type, size_bytes, object_key "
        "FROM contractor_documents "
        "WHERE contractor_id = %s AND doc_category = 'Certificate of Insurance' AND COALESCE(is_superseded, FALSE) = FALSE "
        "ORDER BY id DESC LIMIT 1",
        (contractor_id,),
    ).fetchone()
    if active:
        conn.execute(
            "UPDATE contractor_licenses SET "
            "coi_filename = %s, coi_content_type = %s, coi_size_bytes = %s, coi_object_key = %s, updated_at = now() "
            "WHERE id = %s",
            (active[0], active[1], active[2], active[3], contractor_id),
        )
    else:
        conn.execute(
            "UPDATE contractor_licenses SET "
            "coi_filename = '', coi_content_type = '', coi_size_bytes = 0, coi_object_key = '', updated_at = now() "
            "WHERE id = %s",
            (contractor_id,),
        )
