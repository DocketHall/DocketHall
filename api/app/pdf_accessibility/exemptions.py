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

"""The two exemptions from the accessibility rule, and where an archived file is found.

Archived web content (28 CFR 35.104) is shown only in the document archive, and the usual pages lead to its entry
there. A preexisting document (35.201) stays where it is.
"""
from datetime import date

from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from .. import registry
from ..civic_time import city_timezone, city_today
from ..db import pool
from ..field_errors import field_error
from ..rows import Conn
from .stored_files import stored_pdf_kind
from .status import compliance_date

ARCHIVE_PATH = "/api/pdf/public/archive"

# What must each be confirmed before an exemption is recorded.
CONDITIONS: dict[str, tuple[str, ...]] = {
    "archived_web": ("kept_for_reference", "unchanged_since_archiving"),
    "preexisting_document": ("posted_before_compliance_date", "not_used_and_not_instructions"),
}

# For a module whose documents can stop being exempt. Its trigger passes the kind, and runs only for rows that did.
WITHDRAW_FUNCTION = """
CREATE FUNCTION pdf_withdraw_exemption() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE pdf_triage_status
    SET triage_status = 'active', exempt_reason = '', updated_by = 'system:no-longer-exempt', updated_at = now()
    WHERE source_type = TG_ARGV[0] AND source_id = NEW.id AND triage_status = 'archived_exempt';
    RETURN NEW;
END $$
"""


def withdraw(conn: Conn, source_type: str, source_ids: list[int]) -> None:
    """End the exemptions of documents that may not have one."""
    conn.execute(
        "UPDATE pdf_triage_status "
        "SET triage_status = 'active', exempt_reason = '', updated_by = 'system:no-longer-exempt', updated_at = now() "
        "WHERE source_type = %s AND source_id = ANY(%s) AND triage_status = 'archived_exempt'",
        (source_type, source_ids),
    )


def long_date(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def checked(
    conn: Conn, source_type: str, source_id: int, exemption_type: str, document_date: str, conditions: dict[str, bool]
) -> tuple[date, dict[str, bool]]:
    """The document's date and what was confirmed, or a refusal that says why the file is not exempt."""
    if exemption_type not in CONDITIONS:
        raise field_error("Choose which exemption applies.", "exemption_type")
    kind = stored_pdf_kind(source_type)
    if refusal := kind.never_exempt(conn, source_id):
        raise HTTPException(status_code=400, detail=refusal)
    try:
        made = date.fromisoformat(document_date.strip())
    except ValueError as exc:
        raise field_error("Enter the date of the document.", "document_date") from exc
    limit = compliance_date(conn)
    if made >= limit or made > city_today(conn):
        raise field_error(
            f"The date must be before the compliance date ({long_date(limit)}), and cannot be in the future.",
            "document_date",
        )
    # A new scan of old paper can be archived. A preexisting document must itself have been posted in time.
    if exemption_type == "preexisting_document":
        stored_at = kind.stored_in.stored_at(conn, source_id)
        stored_on = stored_at.astimezone(city_timezone(conn)).date() if stored_at else None
        if stored_on and stored_on >= limit:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"This file was added or replaced here on {long_date(stored_on)}. A preexisting document must be "
                    f"a file posted before the compliance date ({long_date(limit)}) and not replaced on or after that date."
                ),
            )
    missing = [k for k in CONDITIONS[exemption_type] if not conditions.get(k)]
    if missing:
        raise field_error("Confirm every condition. If one is not true, the document is not exempt.", *missing)
    return made, {k: True for k in CONDITIONS[exemption_type]}


def is_public_document(conn: Conn, source_type: str, source_id: int) -> bool:
    """Fail-closed check ensuring the source PDF record is currently publicly visible."""
    found = registry.find_stored_pdf_kind(source_type)
    if not found:
        return False
    module_id, kind = found
    if not registry.is_module_enabled(module_id) or not registry.is_public_card_enabled(kind.public_card):
        return False
    return kind.is_public(conn, source_id)


def entry_url(source_type: str, source_id: int) -> str:
    return f"{ARCHIVE_PATH}?format=html&document={source_type}:{source_id}"


def file_url(source_type: str, source_id: int) -> str:
    return f"{ARCHIVE_PATH}/{source_type}/{source_id}/file"


def archived_ids(conn: Conn, source_type: str, source_ids: list[int]) -> set[int]:
    """Which of these files are archived web content."""
    rows = conn.execute(
        "SELECT source_id FROM pdf_triage_status WHERE source_type = %s AND source_id = ANY(%s) "
        "AND triage_status = 'archived_exempt' AND exemption_type = 'archived_web'",
        (source_type, source_ids),
    ).fetchall()
    return {r["source_id"] for r in rows}


def archive_entry(conn: Conn, source_type: str, source_id: int) -> str:
    """The archive entry of a file the public finds only there, or ''."""
    if source_id not in archived_ids(conn, source_type, [source_id]) or not is_public_document(conn, source_type, source_id):
        return ""
    return entry_url(source_type, source_id)


def moved_to_archive(source_type: str, source_id: int) -> RedirectResponse | None:
    """What a file's usual address answers once it is archived."""
    with pool.connection() as conn:
        page = archive_entry(conn, source_type, source_id)
    return RedirectResponse(page, status_code=303, headers={"Cache-Control": "no-store"}) if page else None
