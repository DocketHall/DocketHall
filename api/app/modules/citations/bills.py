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

"""The bill for a fine set on a complaint."""
import json
import secrets

from ...money import parse_fee_cents
from ...offers import FineBilling
from ...payments.bill_queries import change_charge, insert_bill
from ...payments.schema import normalize_date
from ...rows import Conn
from .queries import locked_citation_of_complaint


def bill_fine(
    conn: Conn,
    *,
    complaint_number: str,
    property_address: str,
    ordinance_section: str,
    fine_cents: int,
    violator_name: str = "",
    due_date: str = "",
    actor_username: str = "system",
) -> None:
    """Auto-create a payable citation bill, or update it when the assessed fine has changed.

    Saving a complaint resends its fine. An unchanged fine must leave the bill alone, or late
    fees and hearing adjustments made on the bill would be lost.
    """
    if fine_cents <= 0:
        return
    try:
        due_date = normalize_date(due_date)
    except ValueError:
        due_date = ""
    desc = f"Code Enforcement Citation ({ordinance_section})" if ordinance_section else f"Code Enforcement Citation ({complaint_number})"
    line_items = [{"label": desc, "amount": f"${fine_cents / 100:.2f}"}]
    existing = locked_citation_of_complaint(conn, complaint_number)
    if existing:
        items = existing["line_items"] if isinstance(existing["line_items"], list) else []
        meta = existing["statement_meta"] if isinstance(existing["statement_meta"], dict) else {}
        billed_fine = meta.get("citation_fine_cents")
        if billed_fine is None:
            billed_fine = parse_fee_cents(items[0].get("amount")) if items else existing["amount_due_cents"] or 0
        if int(billed_fine) == fine_cents or existing["payment_status"] != "unpaid":
            return
        line_items += items[1:]
        change_charge(
            conn,
            existing["id"],
            amount_cents=sum(parse_fee_cents(it.get("amount")) for it in line_items),
            line_items=line_items,
            description=desc,
            service_address=property_address or "",
            due_date=due_date,
            details={"citation_fine_cents": fine_cents},
        )
        return
    insert_bill(conn, {
        "reference_number": f"CIT-{complaint_number.strip().upper()}-{secrets.token_hex(4).upper()}",
        "bill_type": "citation",
        "account_number": complaint_number,
        "payer_name": violator_name.strip()[:160],
        "service_address": property_address or "",
        "description": desc,
        "amount_due_cents": fine_cents,
        "due_date": due_date,
        "created_by": actor_username,
        "line_items": json.dumps(line_items),
        "statement_meta": json.dumps({"citation_fine_cents": fine_cents}),
    })


FINE_BILLING = FineBilling(bill=bill_fine)
