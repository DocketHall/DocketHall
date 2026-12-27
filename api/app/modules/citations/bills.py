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

from ...dates import iso_date
from ...audit import record_audit
from ...field_errors import field_error
from ...money import format_cents, parse_fee_cents
from ...offers import FineBilling
from ...payments.bill_emails import email_waived, told_when_waived
from ...payments.bill_queries import change_charge, insert_bill, waive_fine
from ...payments.bill_status import unpaid_cents
from ...payment_receipts import bill_name
from ...told import who_is_told
from ...rows import Conn
from .queries import locked_citation_of_complaint
from ...words import in_sentence

# How a bill that can no longer be changed from the case is described to staff.
_FIXED = {"partial": "partly paid", "paid": "paid", "waived": "waived", "refunded": "refunded"}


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
) -> list[str]:
    """Make the bill match a new fine: create it, change it, or waive it when the fine is cleared (0).

    Answers what becomes of the bill when it is waived, for the question the case asks. Else nothing.

    Saving a complaint resends its fine. An unchanged fine must leave the bill alone, or late
    fees and hearing adjustments made on the bill would be lost. A bill that has money on it, or was
    closed by staff, is not changed: the save is refused, so that the case and the bill cannot disagree.
    """
    try:
        due_date = iso_date(due_date)
    except ValueError:
        due_date = ""
    desc = f"Code Enforcement Citation ({ordinance_section})" if ordinance_section else f"Code Enforcement Citation ({complaint_number})"
    line_items = [{"label": desc, "amount": format_cents(fine_cents)}]
    existing = locked_citation_of_complaint(conn, complaint_number)
    if existing:
        items = existing["line_items"] if isinstance(existing["line_items"], list) else []
        meta = existing["statement_meta"] if isinstance(existing["statement_meta"], dict) else {}
        billed_fine = meta.get("citation_fine_cents")
        if billed_fine is None:
            billed_fine = parse_fee_cents(items[0].get("amount")) if items else existing["amount_due_cents"] or 0
        billed_fine, status = int(billed_fine), existing["payment_status"]
        # Nothing is owed on a waived or refunded bill, so the case may drop its fine.
        if billed_fine == fine_cents or (not fine_cents and status in ("waived", "refunded")):
            return []
        # A bill waived here by clearing the fine records 0. A fine set again gets a bill of its own.
        if status == "waived" and not billed_fine:
            existing = None
        elif status != "unpaid":
            raise field_error(
                f"Citation bill {existing['reference_number']} is {_FIXED.get(status, in_sentence('bill_status', status))}, "
                "so the fine cannot be changed here. Refund or adjust that bill in the Citations Ledger.",
                "citation_amount",
                status_code=409,
            )
    if existing:
        if not fine_cents:
            waived = waive_fine(conn, existing["id"])
            said = [
                f"Its {bill_name('citation', waived['reference_number'])} is waived, "
                f"so {format_cents(unpaid_cents(waived))} will no longer be owed.",
                who_is_told(conn, told_when_waived(waived)),
            ]
            email_waived(conn, waived)
            record_audit(
                actor_username, "bill.updated", "municipal_bills", existing["id"],
                f"Waived bill {existing['reference_number']}: the fine on complaint {complaint_number} was cleared", conn=conn,
            )
            return said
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
        return []
    if not fine_cents:
        return []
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
    return []


FINE_BILLING = FineBilling(bill=bill_fine)
