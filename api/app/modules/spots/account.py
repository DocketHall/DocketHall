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

"""A resident's own spot reservations, on their My Account page."""
from __future__ import annotations

from datetime import datetime, tzinfo

from ...values.money import format_cents
from ...values.dates import long_date, time_of_day
from ...values.civic_time import city_timezone
from ...registry.module_parts import AccountItem, AccountPage
from ...db.rows import Row
from . import queries
from .links import period_link_name, unpaid_order_path


def _day(value: datetime) -> str:
    return long_date(value)


def _order_href(row: Row) -> str:
    if not row["has_page"]:
        return ""
    if row["status"] == "awaiting_payment":
        return unpaid_order_path(row["order_number"], row["link_name"], row["name"])
    return f"/reserve/{period_link_name(row['link_name'], row['name'])}"


def _order_detail(r: Row, tz: tzinfo) -> str:
    starts, ends = r["starts_at"].astimezone(tz), r["ends_at"].astimezone(tz)
    detail = f"{r['spots']}. {_day(starts)} to {_day(ends)}. Reference {r['order_number']}."
    if r["status"] == "awaiting_payment":
        detail += f" Pay {format_cents(r['total_cents'])} by {_day(r['hold_expires_at'].astimezone(tz))}."
    elif r["status"] == "held":
        detail += f" To keep it, open the link we emailed you by {time_of_day(r['hold_expires_at'].astimezone(tz))}."
    return detail


def account_items(page: AccountPage) -> list[AccountItem]:
    """Spots reserved with this account's address: paid for, or kept until they are paid for or confirmed."""
    if not page.email:
        return []
    tz = city_timezone(page.conn)
    return [
        AccountItem(r["name"], _order_detail(r, tz), r["status"], _order_href(r), "spot_status")
        for r in queries.orders_of_buyer(page.conn, page.email, page.limit)
    ]


def account_orders(page: AccountPage) -> list[dict]:
    """Structured spot reservation orders for the My Account Spot Rentals tab."""
    if not page.email:
        return []
    tz = city_timezone(page.conn)
    return [
        {
            "id": r["id"],
            "order_number": r["order_number"],
            "name": r["name"],
            "spots": r["spots"],
            "starts_at": r["starts_at"].astimezone(tz).isoformat(),
            "ends_at": r["ends_at"].astimezone(tz).isoformat(),
            "total_cents": r["total_cents"],
            "status": r["status"],
            "hold_expires_at": r["hold_expires_at"].astimezone(tz).isoformat() if r["hold_expires_at"] else None,
            "detail": _order_detail(r, tz),
            "href": _order_href(r),
        }
        for r in queries.orders_of_buyer(page.conn, page.email, page.limit, page.offset)
    ]


def order_totals(orders: list[dict]) -> dict[str, int]:
    return {"spot_orders": len(orders)}
