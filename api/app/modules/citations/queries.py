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

"""The SQL that reads citations. They are kept with every other bill, and ``payments/bill_queries.py`` changes them."""
from __future__ import annotations

from ...payments.bill_queries import find_bills
from ...payments.bill_status import OPEN_BILL_STATUSES
from ...registry.notification_items import Bell
from ...db.rows import Conn, Row


def search_citations(conn: Conn, text: str, payment_status: str, limit: int) -> list[Row]:
    """The newest citations. ``text`` is looked for in the number, the person, the address and the violation."""
    searched = ("reference_number", "payer_name", "service_address", "description")
    return find_bills(conn, ["citation"], text=text, searched=searched, payment_status=payment_status, limit=limit)


def locked_citation_of_complaint(conn: Conn, complaint_number: str) -> Row | None:
    return conn.execute(
        "SELECT id, reference_number, payment_status, amount_due_cents, line_items, "
        "(SELECT citation_fine_cents FROM citation_bills WHERE bill_id = municipal_bills.id) AS citation_fine_cents FROM municipal_bills "
        "WHERE bill_type = 'citation' AND account_number = %s ORDER BY id DESC LIMIT 1 FOR UPDATE",
        (complaint_number,),
    ).fetchone()


def was_contested(conn: Conn, reference_number: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM municipal_bills "
        "WHERE UPPER(reference_number) = %s AND bill_type = 'citation' "
        "AND id IN (SELECT bill_id FROM citation_bills WHERE dispute_status <> '')",
        (reference_number,),
    ).fetchone() is not None


def waiting_for_a_hearing(bell: Bell) -> list[Row]:
    """Contested citations that are still owed, all or in part."""
    return bell.rows_waiting(
        """
        SELECT id, reference_number, description, dispute_notes, updated_at
        FROM municipal_bills JOIN citation_bills ON bill_id = id
        WHERE bill_type = 'citation'
          AND dispute_status = 'contested'
          AND payment_status = ANY(%s)
        ORDER BY updated_at DESC
        """,
        (list(OPEN_BILL_STATUSES),),
    )
