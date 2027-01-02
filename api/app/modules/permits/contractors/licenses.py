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
from psycopg import sql

from ....refusals import Refusal
from ....values.money import format_cents
from ....saving.ask_first import ask_first
from ....auth.roles import has_permission
from ....values.civic_time import city_today
from ....values.dates import long_date
from ....values.field_errors import field_error
from ....db.rows import Conn, Row, returned_row
from ..schema import UNDECIDED_PERMIT_STATUSES
from ..values import ContractorStanding, PerformedBy
from ....text.words import in_sentence

# The registration, name and license of a permit's contractor.
ContractorLink = tuple[int | None, str, str]


def _insurance_expired(expires: date | None, today: date) -> bool:
    return expires is not None and expires < today


def ask_before_stopping(conn: Conn, contractor: Row, new_status: str | None) -> None:
    """Suspending or revoking stops somebody's work. `contractor` is as it was before."""
    if new_status not in ("suspended", "revoked") or contractor["status"] in (new_status, "revoked"):
        return
    waiting = returned_row(conn.execute(
        "SELECT COUNT(*) FROM permits WHERE contractor_id = %s AND status = ANY(%s)",
        (contractor["id"], list(UNDECIDED_PERMIT_STATUSES)),
    ))[0]
    revoked = new_status == "revoked"
    ask_first(
        "permits.stop_contractor",
        f"{'Revoke' if revoked else 'Suspend'} the registration of {contractor['business_name']} ({contractor['license_number']})?",
        because=[
            f"Permits still waiting for a decision that name this contractor: {waiting}. They are held back." if waiting else "",
            "Unpaid registration renewal bills are waived until the registration is reinstated." if revoked else "",
            "The contractor is not emailed.",
        ],
        button=f"{'Revoke' if revoked else 'Suspend'} Registration", danger=True,
    )


def ask_before_back_to_review(contractor: Row, what: str) -> None:
    """A contractor whose registration is approved loses that by changing what the city checked, until staff look again."""
    if contractor["status"] != "active":
        return
    ask_first(
        "permits.contractor_back_to_review", f"Send {what} for review?",
        because=[
            f"The registration of {contractor['business_name']} is approved now. It goes back to pending until city staff approve it again.",
            "You cannot take this back yourself.",
        ],
        button="Send for Review",
    )


def refuse_expired_insurance(conn: Conn, contractor_id: int | None) -> None:
    """Refuse an application that names a registered contractor whose recorded insurance has run out."""
    if contractor_id is None:  # harmless: no contractor has a null id, so the query would find none
        return
    row = conn.execute(
        "SELECT business_name, insurance_expires_at FROM contractor_licenses WHERE id = %s", (contractor_id,)
    ).fetchone()
    if row and _insurance_expired(row["insurance_expires_at"], city_today(conn)):
        raise field_error(
            f"The liability insurance of {row['business_name']} has expired. Choose another contractor, "
            "or ask them to send the city a current certificate first.",
            "contractor_id",
        )


def contractors_with_insurance(conn: Conn, contractor_ids: list[int]) -> set[int]:
    """Those with a certificate on file that no passed insurance date has made stale."""
    if not contractor_ids:
        return set()
    rows = conn.execute(
        "SELECT id FROM contractor_licenses WHERE id = ANY(%s) AND coi_object_key <> '' "
        "AND (insurance_expires_at IS NULL OR insurance_expires_at >= %s)",
        (contractor_ids, city_today(conn)),
    ).fetchall()
    return {r["id"] for r in rows}


# ------------------------------------------------------------------ contractor & business licensing + compliance gate

_CONTRACTOR_COLS = (
    "id, license_number, business_name, license_type, contact_name, email, phone, address, "
    "license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
    "bond_amount_cents, bond_expires_at, status, notes, created_at, updated_at, "
    "coi_filename, coi_content_type, coi_size_bytes, coi_object_key"
)


def _approval_refusal(license_expires: date | None, was: str, becomes: str, today: date) -> str:
    """Why a registration may not become active, or "". One that already is active may still be corrected."""
    if becomes != "active" or was == "active" or license_expires is None or license_expires >= today:
        return ""
    return (
        f"This license expired on {long_date(license_expires)}, so the registration cannot be approved. "
        "Enter the expiration date of the renewed license first."
    )


def refuse_approving_expired_license(
    conn: Conn, license_expires: date | None, *, was: str = "", becomes: str
) -> None:
    refusal = _approval_refusal(license_expires, was, becomes, city_today(conn))
    if refusal:
        raise field_error(refusal, "license_expires_at")


def approval_email(contractor: dict) -> tuple[str, str]:
    """The subject and text that tell a contractor of the approval.

    It says that permits can be issued only when nothing on record would hold one back.
    """
    who = f"{contractor['business_name']} (license {contractor['license_number']})"
    if contractor["compliant"]:
        return (
            "Your contractor registration is approved",
            f"The city approved the contractor registration for {who}. "
            "You can now be chosen as the contractor on permit applications.",
        )
    issues = "\n".join(f"- {issue}" for issue in contractor["compliance_issues"])
    return (
        "Your contractor registration still needs something",
        f"The city reviewed the contractor registration for {who}, but permits cannot be issued to you yet:\n{issues}\n\n"
        "Open your registration to correct the dates or upload a current certificate. City staff will then review it again.",
    )


def contractor_update_summary(contractor_id: int, was: str, became: str) -> str:
    """What the audit log says about a changed registration."""
    summary = f"Updated contractor #{contractor_id}"
    return summary if was == became else f"{summary}: status {in_sentence('contractor_status', was)} -> {in_sentence('contractor_status', became)}"


def row_to_contractor(r, today: date) -> dict:
    issues: list[str] = []
    status = r["status"] or "active"
    lic_exp = r["license_expires_at"]
    ins_exp = r["insurance_expires_at"]
    bond_exp = r["bond_expires_at"]
    if status != "active":
        issues.append("The registration is waiting for city review" if status == "pending" else f"The registration is {in_sentence('contractor_status', status)}")
    if lic_exp is not None and lic_exp < today:
        issues.append(f"License expired on {long_date(lic_exp)}")
    if _insurance_expired(ins_exp, today):
        issues.append(f"Liability insurance expired on {long_date(ins_exp)}")
    if bond_exp is not None and bond_exp < today:
        issues.append(f"Surety bond expired on {long_date(bond_exp)}")
    expiring_soon = False
    for d in (lic_exp, ins_exp, bond_exp):
        if d is not None and today <= d <= today + timedelta(days=30):
            expiring_soon = True
    coi_filename = r["coi_filename"] if r["coi_filename"] else ""
    coi_content_type = r["coi_content_type"] if r["coi_content_type"] else ""
    coi_size_bytes = int(r["coi_size_bytes"]) if r["coi_size_bytes"] else 0
    coi_object_key = r["coi_object_key"] if r["coi_object_key"] else ""
    # A recorded date decides: once it passes, an older certificate does not make up for it.
    insured = ins_exp >= today if ins_exp is not None else bool(coi_object_key)
    if ins_exp is None and not insured:
        issues.append("No liability insurance on record")
    return {
        "id": r["id"],
        "license_number": r["license_number"],
        "business_name": r["business_name"],
        "license_type": r["license_type"],
        "contact_name": r["contact_name"],
        "email": r["email"],
        "phone": r["phone"],
        "address": r["address"],
        "license_expires_at": lic_exp.isoformat() if lic_exp else "",
        "insurance_carrier": r["insurance_carrier"],
        "insurance_policy_no": r["insurance_policy_no"],
        "insurance_expires_at": ins_exp.isoformat() if ins_exp else "",
        "bond_amount": format_cents(r["bond_amount_cents"]),
        "bond_expires_at": bond_exp.isoformat() if bond_exp else "",
        "status": status,
        "notes": r["notes"],
        "coi_filename": coi_filename,
        "coi_content_type": coi_content_type,
        "coi_size_bytes": coi_size_bytes,
        "coi_on_file": bool(coi_object_key),
        "insured": insured,
        "documents": [],
        "compliant": len(issues) == 0,
        "expiring_soon": expiring_soon,
        "compliance_issues": issues,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def check_contractor_compliance(
    conn: Conn,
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
            sql.SQL("SELECT {} FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s) AND license_checked").format(
                sql.SQL(_CONTRACTOR_COLS)
            ),
            (lic,),
        ).fetchone()
    else:
        return {"matched": False, "compliant": True, "issues": [], "contractor": None}
    # Ids are easy to count through, so only staff can ask about a registration that isn't active.
    if row and contractor_id is not None and not include_private and (row["status"] or "").lower() != "active":
        row = None
    if not row:
        return {
            "matched": False,
            "compliant": True,
            "issues": [],
            "message": "Not found in local city contractor registry (will be verified by staff during review).",
            "contractor": None,
        }
    c = row_to_contractor(row, city_today(conn))
    if include_private:
        attach_contractor_documents(conn, [c])
        contractor_out = c
    else:
        contractor_out = {
            "id": c["id"],
            "license_number": c["license_number"],
            "business_name": c["business_name"],
            "license_type": c["license_type"],
            "status": c["status"],
            "coi_on_file": c["coi_on_file"],
            "insured": c["insured"],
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


def resolve_contractor_link(
    conn: Conn,
    contractor_id: int | None,
    contractor_name: str,
    contractor_license: str,
    *,
    chosen_by: dict | None = None,
) -> tuple[int | None, str, str]:
    """Resolve contractor_id. A matched registration supplies the name and license, so a permit always
    shows the contractor whose license and insurance are checked.

    `chosen_by` is who picked the id. Ids are easy to count through, so an applicant can only pick an
    active registration or their own. A license number finds a registration only once staff have reviewed it, or
    anybody could register another contractor's number and hold up their permits.
    """
    name = (contractor_name or "").strip()
    lic = (contractor_license or "").strip()
    if contractor_id is not None:
        row = conn.execute(
            "SELECT id, business_name, license_number, status, user_id FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if (
            row and chosen_by is not None and not has_permission(chosen_by, "permits.manage")
            and (row["status"] or "").lower() != "active" and row["user_id"] != chosen_by["id"]
        ):
            row = None
        if not row:
            raise Refusal("Selected contractor registration not found")
        return row["id"], (row["business_name"] or "").strip() or name, (row["license_number"] or "").strip() or lic
    if lic:
        row = conn.execute(
            "SELECT id, business_name, license_number FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s) AND license_checked",
            (lic,),
        ).fetchone()
        if row:
            return row["id"], (row["business_name"] or "").strip() or name, (row["license_number"] or "").strip() or lic
    return None, name, lic


def next_contractor_link(conn: Conn, body, cur: dict, user: dict) -> tuple[int | None, str, str]:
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
            return resolve_contractor_link(conn, None, name or "", lic or "")
        if body.contractor_id != cur_link[0]:
            return resolve_contractor_link(conn, body.contractor_id, name or "", lic or "", chosen_by=user)
    elif name is None and lic is None:
        return cur_link
    elif name == "" and lic == "":
        return None, "", ""
    next_name = cur_link[1] if name is None else name
    if lic is not None and lic.lower() != cur_link[2].lower() and "contractor_id" not in body.model_fields_set:
        return resolve_contractor_link(conn, None, next_name, lic)
    if cur_link[0] is None:
        return resolve_contractor_link(conn, None, next_name, cur_link[2] if lic is None else lic)
    return resolve_contractor_link(conn, cur_link[0], next_name, cur_link[2] if lic is None else lic)


def who_does_the_work(sent: PerformedBy | None, saved: PerformedBy, link: ContractorLink, kind: str) -> tuple[PerformedBy, ContractorLink]:
    """What to save as the person who does the work, with the contractor that goes with it.

    The owner doing the work leaves no contractor, and naming a contractor means that the owner does not do it. An
    annual license does not ask.
    """
    if kind == "annual_license":
        return "", link
    if sent == "owner":
        return "owner", (None, "", "")
    if any(link):
        return "contractor", link
    return saved if sent is None else sent, link


def owner_does_the_work(permit: Row | dict) -> bool:
    """As the applicant said. An application from before that was recorded says it by naming no contractor."""
    if permit["performed_by"] or permit["permit_kind"] == "annual_license":
        return permit["performed_by"] == "owner"
    return not (permit["contractor_id"] or permit["contractor_name"].strip() or permit["contractor_license"].strip())


def standings(conn: Conn, permits: list[Row]) -> dict[int, ContractorStanding]:
    """Whether the contractor of each permit is registered with the city.

    A license that was only typed finds a registration once staff have reviewed it, as in `check_contractor_compliance`.
    """
    found = {
        row["id"]: row["status"] for row in conn.execute(
            "SELECT p.id, c.status FROM permits p JOIN contractor_licenses c ON c.id = p.contractor_id OR (p.contractor_id IS NULL "
            "AND p.contractor_license <> '' AND LOWER(c.license_number) = LOWER(TRIM(p.contractor_license)) AND c.license_checked) "
            "WHERE p.id = ANY(%s)",
            ([permit["id"] for permit in permits],),
        ).fetchall()
    }
    return {permit["id"]: _standing(permit, found.get(permit["id"])) for permit in permits}


def _standing(permit: Row, registration: str | None) -> ContractorStanding:
    if owner_does_the_work(permit):
        return "owner"
    if registration:
        return "pending" if registration == "pending" else "registered"
    return "" if permit["permit_kind"] == "annual_license" and not permit["contractor_name"].strip() else "not_registered"


def attach_contractor_documents(conn: Conn, contractors: list[dict]) -> list[dict]:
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
        by_cid.setdefault(d["contractor_id"], []).append({
            "id": d["id"],
            "contractor_id": d["contractor_id"],
            "doc_category": d["doc_category"],
            "title": d["title"],
            "filename": d["filename"],
            "content_type": d["content_type"],
            "size_bytes": d["size_bytes"],
            "uploaded_by": d["uploaded_by"],
            "revision_round": d["revision_round"] if d["revision_round"] is not None else 1,
            "is_superseded": bool(d["is_superseded"]),
            "created_at": d["created_at"].isoformat() if d["created_at"] else None,
        })
    for c in contractors:
        c["documents"] = by_cid.get(c["id"], [])
    return contractors
