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

from ..values.money import format_cents
from ..auth import roles as auth_roles
from ..registry.notification_items import ActionItem, Bell, snippet
from .bills import bill_types_allowed_for, bill_ledger_route
from .stripe_api import KEY_REJECTED
from ..text.words import words_for


def unapplied_payment_items(bell: Bell) -> list[ActionItem]:
    """Captured online payments that could not be credited."""
    items: list[ActionItem] = []

    bill_types = sorted(bill_types_allowed_for(bell.user))
    rows = bell.rows_waiting(
        "SELECT id, reference_number, item_type, bill_type, amount_cents, reason, created_at "
        "FROM unapplied_payments WHERE status = 'open' "
        "AND (%s OR (item_type = 'bill' AND bill_type = ANY(%s))) ORDER BY id",
        (auth_roles.has_permission(bell.user, "billing.manage"), bill_types),
    )
    for r in rows:
        ref_num, created_at = r["reference_number"], r["created_at"]
        items.append({
            "key": f"payment-unapplied-{r['id']}",
            "category": "billing",
            "badge": "Payment Not Credited",
            "severity": "urgent",
            "title": f"{format_cents(r['amount_cents'])} · {ref_num or words_for('paid_item', r['item_type'])}",
            "detail": snippet(r["reason"]) or "Apply this payment to a bill or refund it in Stripe.",
            "route": f"#{bill_ledger_route(r['bill_type'])}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def payment_reversal_items(bell: Bell) -> list[ActionItem]:
    """Payments disputed with the card company or refunded in Stripe, and refunds that failed."""
    rows = bell.rows_waiting(
        "SELECT id, kind, reference_number, item_type, bill_type, amount_cents, reason, created_at "
        "FROM payment_reversals WHERE status = 'open' "
        "AND (%s OR (item_type = 'bill' AND bill_type = ANY(%s))) ORDER BY id",
        (auth_roles.has_permission(bell.user, "billing.manage"), sorted(bill_types_allowed_for(bell.user))),
    )
    return [
        {
            "key": f"payment-reversal-{r['id']}",
            "category": "billing",
            "badge": {"dispute": "Payment Disputed", "refund_failed": "Refund Failed"}.get(r["kind"], "Refunded in Stripe"),
            "severity": "urgent",
            "title": f"{format_cents(r['amount_cents'])} · {r['reference_number'] or words_for('paid_item', r['item_type'])}",
            "detail": snippet(r["reason"]) or "Decide what this changes in DocketHall.",
            "route": f"#{bill_ledger_route(r['bill_type'])}",
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


def card_refund_items(bell: Bell) -> list[ActionItem]:
    """Card refunds that were only recorded here, on bills and permits paid through Stripe.

    Recording one sends no money back. It is listed until Stripe reports a refund of that payment, or staff dismiss it.
    """
    bill_types = sorted(bill_types_allowed_for(bell.user))
    everything = auth_roles.has_permission(bell.user, "billing.manage")
    rows = bell.rows_waiting(
        "SELECT t.id, t.amount_cents, t.created_at, b.reference_number, b.bill_type "
        "FROM bill_transactions t JOIN municipal_bills b ON b.id = t.bill_id "
        "WHERE t.kind = 'refund' AND t.payment_method = 'card' AND (%s OR b.bill_type = ANY(%s)) "
        "AND EXISTS (SELECT 1 FROM bill_transactions p WHERE p.bill_id = b.id AND p.payment_method = 'stripe') "
        "AND NOT EXISTS (SELECT 1 FROM payment_reversals r WHERE r.item_type = 'bill' AND r.item_id = b.id "
        "AND r.kind = 'refund') "
        "ORDER BY t.id DESC",
        (everything, bill_types),
    )
    return [
        {
            "key": f"payment-cardrefund-{r['id']}",
            "category": "billing",
            "badge": "Card Not Refunded",
            "severity": "urgent",
            "title": f"{format_cents(r['amount_cents'])} · {r['reference_number']}",
            "detail": "The refund is only recorded here. Refund the card in Stripe.",
            "route": f"#{bill_ledger_route(r['bill_type'])}",
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


def stripe_key_items(bell: Bell) -> list[ActionItem]:
    """Card payment switched on with a key that Stripe has rejected, or has never confirmed."""
    rows = bell.rows_waiting(
        "SELECT last_status, updated_at FROM core_integrations "
        "WHERE provider = 'stripe' AND enabled AND validated_at IS NULL"
    )
    return [
        {
            # A later change to the settings is a new item, even for someone who dismissed this one.
            "key": f"payment-stripekey-{int(r['updated_at'].timestamp())}",
            "category": "billing",
            "badge": "Card Payment Problem",
            "severity": "urgent",
            "title": KEY_REJECTED if r["last_status"] == KEY_REJECTED else "Stripe has not confirmed the secret key",
            "detail": "Residents may not be able to pay by card. Save and validate the Stripe settings.",
            "route": "#integrations/payments",
            "created_at": r["updated_at"].isoformat(),
        }
        for r in rows
    ]
