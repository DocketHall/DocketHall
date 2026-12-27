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

from datetime import datetime

from ...money import format_cents
from ...dates import long_date
from ...civic_time import city_timezone
from ...module_parts import AccountItem, AccountPage
from . import queries
from .links import period_link_name, unpaid_order_path


def _day(value: datetime) -> str:
    return long_date(value)


def _time(value: datetime) -> str:
    return f"{value:%H:%M}"


def account_items(page: AccountPage) -> list[AccountItem]:
    """Spots reserved with this account's address: paid for, or kept until they are paid for or confirmed."""
    if not page.email:
        return []
    tz = city_timezone(page.conn)
    items = []
    for r in queries.orders_of_buyer(page.conn, page.email, page.limit):
        starts, ends = r["starts_at"].astimezone(tz), r["ends_at"].astimezone(tz)
        detail = f"{r['spots']}. {_day(starts)} to {_day(ends)}. Reference {r['order_number']}."
        if r["status"] == "awaiting_payment":
            detail += f" Pay {format_cents(r['total_cents'])} by {_day(r['hold_expires_at'].astimezone(tz))}."
        elif r["status"] == "held":
            detail += f" To keep it, open the link we emailed you by {_time(r['hold_expires_at'].astimezone(tz))}."
        # The page closes with the season.
        href = f"/reserve/{period_link_name(r['link_name'], r['name'])}" if r["has_page"] else ""
        if href and r["status"] == "awaiting_payment":
            href = unpaid_order_path(r["order_number"], r["link_name"], r["name"])
        items.append(AccountItem(r["name"], detail, r["status"], href, "spot_status"))
    return items
