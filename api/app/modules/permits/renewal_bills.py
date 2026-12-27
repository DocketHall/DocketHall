"""The bill that asks for a license's renewal fee.

A renewal is charged once: on this bill, or on the renewal application when the city sent no bill.
"""

import re

from ...money import format_cents
from ...payments.bill_queries import standing_bills
from ...payments.bill_status import owed_cents
from ...rows import Conn, Row
from ...words import in_sentence


def license_bill_start(permit_id: int | None) -> str:
    """How the reference of every renewal bill of this license starts."""
    return f"REN-LIC-{permit_id}-"


def license_bill_reference(permit_id: int, expires_on: str) -> str:
    return f"{license_bill_start(permit_id)}{expires_on[:4]}"


def bill_for_renewal(conn: Conn, permit_id: int, expires_on: str | None) -> str:
    """The reference of the bill that already asks for this renewal's fee, or ""."""
    if not expires_on:
        return ""
    bills = standing_bills(conn, [license_bill_reference(permit_id, expires_on)])
    return bills[0]["reference_number"] if bills else ""


def _fee_on_bill(bill: Row) -> dict:
    """What a permit says about the bill its fee is on. Staff and the holder read `text`."""
    reference, owed = bill["reference_number"], owed_cents(bill)
    settled = {"paid": "is paid", "waived": "was waived"}.get(bill["payment_status"], f"is {in_sentence('bill_status', bill['payment_status'])}")
    return {
        "reference_number": reference,
        "payment_status": bill["payment_status"],
        "owed_cents": owed,
        "text": f"The fee is on bill {reference}, " + (f"and {format_cents(owed)} of it is unpaid." if owed else f"which {settled}."),
    }


def fees_on_bills(conn: Conn, permits: list[Row]) -> dict[int, dict]:
    """The bill that stands for the fee of each of these permits, by the ID of the permit. Most have none."""
    renewed = {p["renewed_from_id"]: p["id"] for p in permits if p["renewed_from_id"]}
    if not renewed:  # harmless: only saves asking the database for nothing
        return {}
    licenses = conn.execute(
        "SELECT id, expires_at FROM permits WHERE id = ANY(%s) AND expires_at IS NOT NULL", (list(renewed),)
    ).fetchall()
    references = {license_bill_reference(r["id"], r["expires_at"].isoformat()): renewed[r["id"]] for r in licenses}
    return {references[bill["reference_number"]]: _fee_on_bill(bill) for bill in standing_bills(conn, list(references))}


def lock_renewals_charged_on(conn: Conn, reference: str) -> None:
    conn.execute("SELECT id FROM permits WHERE id = ANY(%s) ORDER BY id FOR UPDATE", (renewals_charged_on(conn, reference),))


def renewals_charged_on(conn: Conn, reference: str) -> list[int]:
    """The renewals of the license that this is a renewal bill of."""
    named = re.fullmatch(license_bill_start(0).replace("0", r"(\d+)") + r"\d{4}", reference)
    if not named:
        return []
    return [r["id"] for r in conn.execute("SELECT id FROM permits WHERE renewed_from_id = %s ORDER BY id", (int(named[1]),)).fetchall()]
