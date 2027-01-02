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

"""Adding a contractor's registration and saving a change to one, whoever does it."""
from collections.abc import Iterator
from contextlib import contextmanager

from psycopg import sql
from psycopg.errors import UniqueViolation

from ....refusals import Conflict, NotAllowed, NotFound, Refusal
from ....values.money import read_cents
from ....audit import record_audit
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date
from ....db import pool
from ....messages.mail import send_direct_email
from ....limits.public_limits import within_limit
from ....db.rows import Conn, Row, require_row, returned_row
from ....messages.told import was_told
from ....saving.two_editors import NOT_NAMED
from ....saving.writes import NOW, update_row
from . import queries
from ..activity import log_activity
from .licenses import (
    _CONTRACTOR_COLS,
    approval_email,
    ask_before_stopping,
    contractor_update_summary,
    refuse_approving_expired_license,
    row_to_contractor,
)
from ..models import CONTRACTOR_STATUSES, ContractorIn, ContractorPatch, ContractorSelfPatchIn
from ..status.revocation import follow_contractor_status

NO_COI = {"coi_filename": "", "coi_content_type": "", "coi_size_bytes": 0, "coi_object_key": ""}
_DATES = {"license_expires_at": "License", "insurance_expires_at": "Insurance", "bond_expires_at": "Bond"}


def typed_changes(body: ContractorPatch | ContractorSelfPatchIn) -> dict:
    """The columns a form changes. A field left as None stays, and a date left blank is removed.

    A contractor's own form has no status and no staff notes, so it can never change them.
    """
    changes: dict[str, object] = {}
    for field, typed in body.model_dump(exclude_none=True, exclude={"status"}).items():
        if field in _DATES:
            changes[field] = parse_optional_date(typed, f"{_DATES[field]} expiration date must be YYYY-MM-DD")
        elif field == "bond_amount":
            changes["bond_amount_cents"] = read_cents(typed)
        else:
            changes[field] = typed.strip()
    return changes


@contextmanager
def unused_license_number() -> Iterator[None]:
    """Around a statement that saves a registration: says so when another one has the number, in any letter case."""
    try:
        yield
    except UniqueViolation:
        raise Conflict("Another contractor has this license number") from None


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
        raise NotAllowed(
            f"Your contractor registration is {status} and cannot be updated online; please contact City Hall for reinstatement.",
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


def _link_waiting_permits(conn: Conn, contractor: Row, username: str) -> None:
    """Name a contractor whom staff have just approved on the open permits that gave the license number."""
    for permit_id in queries.permits_waiting_for(conn, contractor["license_number"]):
        queries.name_contractor(conn, permit_id, contractor["id"])
        log_activity(
            conn, permit_id, "Contractor Linked", username,
            f"{contractor['business_name']} ({contractor['license_number']}) is registered now",
        )


def add_contractor(body: ContractorIn, user: dict) -> dict:
    """Add a contractor license to the registry."""
    lic = body.license_number
    biz = body.business_name
    status = body.status.strip().lower()
    if status not in CONTRACTOR_STATUSES:
        raise Refusal("Invalid contractor status")
    lic_exp = parse_optional_date(body.license_expires_at, "License expiration date must be YYYY-MM-DD")
    ins_exp = parse_optional_date(body.insurance_expires_at, "Insurance expiration date must be YYYY-MM-DD")
    bond_exp = parse_optional_date(body.bond_expires_at, "Bond expiration date must be YYYY-MM-DD")

    with pool.connection() as conn:
        refuse_approving_expired_license(conn, lic_exp, becomes=status)
        with unused_license_number():
            row = returned_row(conn.execute(
                "INSERT INTO contractor_licenses "
                "(license_number, business_name, license_type, contact_name, email, phone, address, "
                " license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
                " bond_amount_cents, bond_expires_at, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                f"RETURNING {_CONTRACTOR_COLS}",
                (
                    lic,
                    biz,
                    body.license_type.strip() or "General Contractor",
                    body.contact_name.strip(),
                    body.email,
                    body.phone,
                    body.address.strip(),
                    lic_exp,
                    body.insurance_carrier.strip(),
                    body.insurance_policy_no.strip(),
                    ins_exp,
                    read_cents(body.bond_amount),
                    bond_exp,
                    status,
                    body.notes.strip(),
                ),
            ))
        if status == "active":
            _link_waiting_permits(conn, row, user["username"])
        record_audit(user["username"], "permits.contractor_create", "contractor_licenses", str(row["id"]), f"{lic} ({biz})", conn=conn)
    return row_to_contractor(row, city_today())


def edit_contractor(contractor_id: int, body: ContractorPatch, user: dict) -> dict:
    """Change a contractor license. Fields left as None stay."""
    new_status = body.status.strip().lower() if body.status is not None else None
    if new_status is not None and new_status not in CONTRACTOR_STATUSES:
        raise Refusal("Invalid contractor status")
    with pool.connection() as conn, conn.transaction():
        cur = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s FOR UPDATE").format(sql.SQL(_CONTRACTOR_COLS)),
            (contractor_id,),
        ).fetchone()
        if not cur:
            raise NotFound("Contractor license not found")
        changes = typed_changes(body)
        if new_status is not None:
            changes["status"] = new_status
            if new_status != "pending":
                changes["license_checked"] = True
        refuse_approving_expired_license(
            conn, changes.get("license_expires_at", cur["license_expires_at"]), was=cur["status"], becomes=new_status or cur["status"],
        )
        row = save_contractor(conn, contractor_id, changes)
        ask_before_stopping(conn, cur, new_status)  # after everything that could refuse the change
        follow_contractor_status(conn, contractor_id, new_status or cur["status"], actor=user["username"])
        if row["status"] == "active":
            _link_waiting_permits(conn, row, user["username"])
        contractor = row_to_contractor(row, city_today(conn))
        if cur["status"] == "pending" and row["status"] == "active":
            subject, text = approval_email(contractor)
            sent = bool(row["email"]) and send_direct_email(
                [row["email"]], subject, text, link_path="/app/my-account/contractor", conn=conn,
            )
            contractor["told"] = was_told(row["email"], sent)
        record_audit(user["username"], "permits.contractor_update", "contractor_licenses", str(contractor_id), contractor_update_summary(contractor_id, cur["status"], row["status"]), conn=conn)
    return contractor
