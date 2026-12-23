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

"""Action items about bills and payments for the notification bell."""
from __future__ import annotations

from ..auth import roles as auth_roles
from ..notification_items import snippet
from .bills import bill_types_allowed_for, bill_ledger_route
from ..rows import Cursor


def contested_citation_items(cur: Cursor) -> list[dict]:
    """Unpaid citations that were contested."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, reference_number, description, dispute_notes, updated_at
        FROM municipal_bills
        WHERE bill_type = 'citation'
          AND dispute_status = 'contested'
          AND payment_status = 'unpaid'
        ORDER BY updated_at DESC
        LIMIT 20
        """
    )
    for r in cur.fetchall():
        ref_num, bdesc, updated_at = r["reference_number"], r["description"], r["updated_at"]
        items.append({
            "key": f"citation-contested-{r['id']}",
            "category": "citations",
            "badge": "Citation Contested",
            "severity": "urgent",
            "title": f"{ref_num} · {snippet(bdesc, 50)}" if (bdesc or "").strip() else ref_num,
            "detail": snippet(r["dispute_notes"]) or "Contested online — hearing/review requested.",
            "route": "#citations-manage",
            "created_at": updated_at.isoformat() if updated_at else "",
        })
    return items


def unapplied_payment_items(cur: Cursor, user: dict) -> list[dict]:
    """Captured online payments that could not be credited."""
    items: list[dict] = []

    bill_types = sorted(bill_types_allowed_for(user))
    cur.execute(
        "SELECT id, reference_number, item_type, bill_type, amount_cents, reason, created_at "
        "FROM unapplied_payments WHERE status = 'open' "
        "AND (%s OR (item_type = 'bill' AND bill_type = ANY(%s))) ORDER BY id LIMIT 20",
        (auth_roles.has_permission(user, "settings.manage"), bill_types),
    )
    for r in cur.fetchall():
        ref_num, created_at = r["reference_number"], r["created_at"]
        items.append({
            "key": f"payment-unapplied-{r['id']}",
            "category": "billing",
            "badge": "Payment Not Credited",
            "severity": "urgent",
            "title": f"${r['amount_cents'] / 100:,.2f} · {ref_num or r['item_type'].replace('_', ' ')}",
            "detail": snippet(r["reason"]) or "Apply this payment to a bill or refund it in Stripe.",
            "route": f"#{bill_ledger_route(r['bill_type'])}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
