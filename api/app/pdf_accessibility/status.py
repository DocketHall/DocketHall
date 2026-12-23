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
from typing import Any

from fastapi import HTTPException
from psycopg.errors import UndefinedTable
from ..auth import roles as auth_roles
from ..rows import Conn


_VALID_SOURCE_TYPES = (
    "agenda_document",
    "agenda_packet",
    "agenda_minutes",
    "notice",
    "codification",
    "record",
)


_SOURCE_TYPE_PERMS: dict[str, str] = {
    "agenda_document": "agendas.manage",
    "agenda_packet": "agendas.manage",
    "agenda_minutes": "agendas.manage",
    "notice": "notices.manage",
    "codification": "codification.manage",
    "record": "records.manage",
}

_CONTACT_KEYS = ("contact_name", "contact_title", "contact_phone", "contact_email", "remediation_target")


def source_types_for(user: dict) -> list[str]:
    """The kinds of stored document this person's own permissions open."""
    return [st for st, perm in _SOURCE_TYPE_PERMS.items() if auth_roles.has_permission(user, perm)]


def require_source_permission(user: dict, source_type: str) -> None:
    """Managing settings runs the PDF tools; it does not open another department's documents."""
    st = (source_type or "").strip().lower()
    if st not in _VALID_SOURCE_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    if st not in source_types_for(user):
        raise HTTPException(status_code=403, detail=f"Permission '{_SOURCE_TYPE_PERMS[st]}' is required for {st} documents")


def mark_companion_stale_if_changed(conn: Conn, source_type: str, source_id: int, new_sha256: str) -> bool:
    """Mark an approved/draft companion stale and auto-revoke archived_exempt when source PDF changes."""
    if not new_sha256 or source_type not in _VALID_SOURCE_TYPES:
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


def get_accessibility_contact(conn: Conn) -> dict[str, Any]:
    """The city's configured accessibility contact. Empty strings mean staff have not filled it in."""
    row = conn.execute(
        f"SELECT {', '.join(_CONTACT_KEYS)}, remediation_sla_days FROM pdf_accessibility_settings WHERE id = 1"
    ).fetchone()
    contact = {key: row[key] if row else "" for key in _CONTACT_KEYS}
    return {**contact, "response_business_days": int((row and row["remediation_sla_days"]) or 5)}


def setup_warnings(conn: Conn) -> list[str]:
    """What staff still have to do before the accessibility information residents see is complete."""
    contact = get_accessibility_contact(conn)
    out: list[str] = []
    if not contact["contact_phone"] or not contact["contact_email"]:
        out.append("Add the accessibility contact's phone number and email. Residents currently see no direct way to reach someone.")
    if not contact["remediation_target"]:
        out.append("Say by when older documents will be fixed. The accessibility statement currently says no date is set.")
    try:
        with conn.transaction():
            row = conn.execute("SELECT body, is_public FROM city_pages WHERE slug = 'accessibility-statement'").fetchone()
    except UndefinedTable:
        row = None
    if row:
        body = (row["body"] or "").lower()
        if "fully conforms" in body or "fully compliant" in body:
            out.append("The accessibility statement page still claims full conformance. Edit it, or replace it with the current template.")
        if "[phone number]" in body or "[name / title]" in body or "@yourcity.gov" in body:
            out.append("The accessibility statement page still contains placeholder contact details.")
    return out
