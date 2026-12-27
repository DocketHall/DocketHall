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

"""Saving a change to a contractor's registration, whoever makes it."""
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ...dates import parse_optional_date
from ...public_limits import within_limit
from ...rows import Conn, Row, require_row
from ...two_editors import NOT_NAMED
from ...writes import NOW, update_row
from .contractors import _CONTRACTOR_COLS
from .models import ContractorPatch, ContractorSelfPatchIn

NO_COI = {"coi_filename": "", "coi_content_type": "", "coi_size_bytes": 0, "coi_object_key": ""}
_DATES = {"license_expires_at": "License", "insurance_expires_at": "Insurance", "bond_expires_at": "Bond"}


def typed_changes(body: ContractorPatch | ContractorSelfPatchIn) -> dict:
    """The columns a form changes. A field left as None stays, and a date left blank is removed.

    A contractor's own form has no status and no staff notes, so it can never change them.
    """
    changes = {}
    for field, typed in body.model_dump(exclude_none=True, exclude={"status"}).items():
        if field in _DATES:
            changes[field] = parse_optional_date(typed, f"{_DATES[field]} expiration date must be YYYY-MM-DD")
        else:
            changes[field] = typed.strip()
    return changes


@contextmanager
def unused_license_number() -> Iterator[None]:
    """Around a statement that saves a registration: says so when another one has the number, in any letter case."""
    try:
        yield
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="Another contractor has this license number") from None


def save_contractor(
    conn: Conn, contractor_id: int, changes: dict, returning: str = _CONTRACTOR_COLS, *, by_contractor: bool = False
) -> Row:
    """Every change to a registration that exists goes through here. A contractor is not told which member of staff changed it."""
    with unused_license_number():
        return require_row(update_row(
            conn, "contractor_licenses", {**changes, "updated_at": NOW}, {"id": contractor_id}, returning,
            logged=NOT_NAMED if by_contractor else None,
        ))


def refuse_barred_contractor(status: str) -> None:
    """A contractor cannot get past a suspension or a revocation by sending something new."""
    if status in ("revoked", "suspended"):
        raise HTTPException(
            status_code=403,
            detail=f"Your contractor registration is {status} and cannot be updated online; please contact City Hall for reinstatement.",
        )


def may_email_staff_about(contractor_id: int) -> bool:
    """Whether staff get one more email about what this contractor sent for review. It is saved either way."""
    return within_limit("contractor_review_email", str(contractor_id), 2, 3600)


def sync_contractor_active_coi(conn: Conn, contractor_id: int) -> None:
    """Show the newest certificate that nothing has replaced as the one in use."""
    active = conn.execute(
        "SELECT filename AS coi_filename, content_type AS coi_content_type, size_bytes AS coi_size_bytes, object_key AS coi_object_key "
        "FROM contractor_documents "
        "WHERE contractor_id = %s AND doc_category = 'Certificate of Insurance' AND COALESCE(is_superseded, FALSE) = FALSE "
        "ORDER BY id DESC LIMIT 1",
        (contractor_id,),
    ).fetchone()
    save_contractor(conn, contractor_id, {column: active[column] for column in NO_COI} if active else NO_COI)
