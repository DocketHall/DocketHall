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

"""The addresses of what is on sale: /reserve/<link name>."""
from __future__ import annotations

import re

from ...registry.reserve_links import LINK_NAME_MAX, is_link_name
from ...db.rows import Conn
from ...values.slugs import slugify



def _without_year(period_name: str) -> str:
    return re.sub(r"\b(19|20)[0-9]{2}\b", " ", period_name or "")


def _link_from(period_name: str, to_slug) -> str:
    slug = to_slug(_without_year(period_name)) or "spots"
    return slug if is_link_name(slug) else to_slug(f"rent-{slug}")


def default_link_name(period_name: str) -> str:
    """A link name from a period's name, without the year, so next year's copy can share it."""
    return _link_from(period_name, lambda text: slugify(text, max_len=LINK_NAME_MAX))


def _first_link_rule(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:LINK_NAME_MAX].rstrip("-")


def period_link_name(link_name: str, period_name: str) -> str:
    """The address of a saved period.

    Periods saved before link names were stored have none. Their address is printed on
    notices and in emails, so it is still made the way it was then: do not change that rule.
    """
    return link_name or _link_from(period_name, _first_link_rule)


def unpaid_order_path(order_number: str, link_name: str, period_name: str) -> str:
    """The page of a period with an order that is not paid yet, so that its buyer can pay or cancel it."""
    return f"/reserve/{period_link_name(link_name, period_name)}?order={order_number}"


def new_link_name(conn: Conn, period_name: str) -> str:
    """The link name for a new period: an earlier season's, if it has the same name."""
    before = period_link_name("", period_name)
    link = default_link_name(period_name)
    if before != link:
        season = " ".join(_without_year(period_name).lower().split())
        for r in conn.execute("SELECT link_name, name FROM spot_periods").fetchall():
            stored, name = r["link_name"], r["name"]
            if period_link_name(stored, name) == before and " ".join(_without_year(name).lower().split()) == season:
                return before
    return link


def spot_order_page(conn: Conn, order_id: int) -> str:
    row = conn.execute(
        "SELECT p.link_name, p.name FROM spot_orders o JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    return f"/reserve/{period_link_name(row['link_name'], row['name'])}" if row else "/reserve"
