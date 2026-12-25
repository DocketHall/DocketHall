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

"""What the database says about a PDF's web version and the city's accessibility details."""
from datetime import date
from typing import Any

from fastapi import HTTPException
from psycopg.errors import UndefinedTable
from ..auth import roles as auth_roles
from ..pdf.ua import esc
from ..registry import find_stored_pdf_kind, get_all_registered_modules, stored_pdf_kinds
from ..rows import Conn, returned_row
from ..site_settings.queries import load_site_settings


# The ADA rule's date for a government with fewer than 50,000 people. A larger one has April 26, 2027.
DEFAULT_COMPLIANCE_DATE = date(2028, 4, 26)
_CONTACT_KEYS = ("contact_name", "contact_title", "contact_phone", "contact_email", "remediation_target")


def source_types_for(user: dict) -> list[str]:
    """The kinds of stored document this person's own permissions open."""
    return [kind.source_type for _, kind in stored_pdf_kinds() if auth_roles.has_permission(user, kind.permission)]


def require_source_permission(user: dict, source_type: str) -> None:
    """Managing settings runs the PDF tools; it does not open another department's documents."""
    st = (source_type or "").strip().lower()
    found = find_stored_pdf_kind(st)
    if not found:
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    if not auth_roles.has_permission(user, found[1].permission):
        raise HTTPException(status_code=403, detail=f"Permission '{found[1].permission}' is required for {st} documents")
    if found[1].check_only:
        raise HTTPException(status_code=400, detail="This private file is only checked. It cannot be changed or published here.")


def mark_companion_stale_if_changed(conn: Conn, source_type: str, source_id: int, new_sha256: str) -> bool:
    """Mark an approved/draft companion stale and auto-revoke archived_exempt when source PDF changes."""
    if not new_sha256 or not find_stored_pdf_kind(source_type):
        return False
    cur = conn.execute(
        "UPDATE accessible_html_companions "
        "SET status = 'stale', updated_at = now() "
        "WHERE source_type = %s AND source_id = %s "
        "AND source_sha256 <> %s "
        "AND status IN ('approved', 'draft') "
        "RETURNING id",
        (source_type, source_id, new_sha256),
    ).fetchone()
    # ADA Title II archived web content must remain unmodified: revoke archived_exempt if file changed.
    conn.execute(
        "UPDATE pdf_triage_status "
        "SET triage_status = 'active', "
        "    exempt_reason = '', "
        "    source_sha256 = %s, "
        "    updated_by = 'system:file-changed', "
        "    updated_at = now() "
        "WHERE source_type = %s AND source_id = %s "
        "AND triage_status = 'archived_exempt' "
        "AND (source_sha256 = '' OR source_sha256 <> %s)",
        (new_sha256, source_type, source_id, new_sha256),
    )
    return cur is not None


def compliance_date(conn: Conn) -> date:
    """From when the city's documents must be accessible."""
    row = conn.execute("SELECT compliance_date FROM pdf_accessibility_settings WHERE id = 1").fetchone()
    return row["compliance_date"] if row and row["compliance_date"] else DEFAULT_COMPLIANCE_DATE


def what_a_change_withdraws(conn: Conn, source_type: str, source_id: int) -> tuple[bool, bool]:
    """Whether changing this file takes down an approved web version, and whether it ends an exemption."""
    row = returned_row(conn.execute(
        "SELECT EXISTS (SELECT 1 FROM accessible_html_companions "
        "               WHERE source_type = %(st)s AND source_id = %(sid)s AND status = 'approved') AS approved, "
        "       EXISTS (SELECT 1 FROM pdf_triage_status "
        "               WHERE source_type = %(st)s AND source_id = %(sid)s AND triage_status = 'archived_exempt') AS exempt",
        {"st": source_type, "sid": source_id},
    ))
    return row["approved"], row["exempt"]


def get_accessibility_contact(conn: Conn) -> dict[str, Any]:
    """The city's configured accessibility contact. Empty strings mean staff have not filled it in."""
    row = conn.execute(
        f"SELECT {', '.join(_CONTACT_KEYS)}, remediation_sla_days FROM pdf_accessibility_settings WHERE id = 1"
    ).fetchone()
    contact = {key: row[key] if row else "" for key in _CONTACT_KEYS}
    return {**contact, "response_business_days": int((row and row["remediation_sla_days"]) or 5)}


def contact_line(contact: dict[str, Any]) -> str:
    """Who to ask, and how: "Jo Lee, ADA Coordinator: 555-0100 or jo@city.example"."""
    who = ", ".join(p for p in (contact["contact_name"], contact["contact_title"]) if p) or "City Hall"
    reach = " or ".join(p for p in (contact["contact_phone"], contact["contact_email"]) if p)
    return f"{who}: {reach}" if reach else who


def other_format_html(conn: Conn) -> str:
    """The line on a mailed paper that says how to get another format.

    Without an accessibility contact it gives City Hall's phone number; with neither, nothing is printed.
    """
    contact = get_accessibility_contact(conn)
    if contact["contact_phone"] or contact["contact_email"]:
        who = contact_line(contact)
    elif phone := load_site_settings(conn)["office_phone"].strip():
        who = f"City Hall: {phone}"
    else:
        return ""
    return f"<p>To get this in another format, such as large print, contact {esc(who)}.</p>"


def _missing_contact_warning(conn: Conn, contact: dict[str, Any]) -> str:
    """What residents get while the accessibility contact's phone number or email is missing."""
    if contact["contact_phone"]:
        return "Add the accessibility contact's email. Residents currently have only a phone number to reach someone."
    if contact["contact_email"]:
        return "Add the accessibility contact's phone number. Residents currently have only an email address to reach someone."
    papers = "give City Hall's phone number" if load_site_settings(conn)["office_phone"].strip() else "give no way to ask"
    return (
        "Add the accessibility contact's phone number and email. Until then, the accessibility statement and request "
        f"forms give no direct way to reach someone, and mailed papers {papers}."
    )


def setup_warnings(conn: Conn) -> list[str]:
    """What staff still have to do before the accessibility information residents see is complete."""
    contact = get_accessibility_contact(conn)
    out: list[str] = []
    if not contact["contact_phone"] or not contact["contact_email"]:
        out.append(_missing_contact_warning(conn, contact))
    if not contact["remediation_target"]:
        out.append("Say by when older documents will be fixed. The accessibility statement currently says no date is set.")
    for mod in get_all_registered_modules():
        if mod.public.accessibility_warnings:
            try:
                with conn.transaction():
                    out += mod.public.accessibility_warnings(conn)
            except UndefinedTable:
                continue
    return out
