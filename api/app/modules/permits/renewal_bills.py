"""The bill that asks for a license's renewal fee.

A renewal is charged once: on this bill, or on the renewal application when the city sent no bill.
"""

from ...payments.bill_queries import standing_bill
from ...rows import Conn


def license_bill_start(permit_id: int | None) -> str:
    """How the reference of every renewal bill of this license starts."""
    return f"REN-LIC-{permit_id}-"


def license_bill_reference(permit_id: int, expires_on: str) -> str:
    return f"{license_bill_start(permit_id)}{expires_on[:4]}"


def bill_for_renewal(conn: Conn, permit_id: int, expires_on: str | None) -> str:
    """The reference of the bill that already asks for this renewal's fee, or ""."""
    if not expires_on:
        return ""
    bill = standing_bill(conn, license_bill_reference(permit_id, expires_on))
    return bill["reference_number"] if bill else ""
