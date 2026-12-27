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

"""What the public pages of this module answer, for the generated API description."""
from __future__ import annotations

from ...answers import PublicAnswer



class SpotSaleMapOut(PublicAnswer):
    id: int
    name: str
    description: str


class SpotFieldOut(PublicAnswer):
    """One question a spot application asks."""

    key: str | None = None
    label: str | None = None
    type: str | None = None
    options: list[str] | None = None
    required: bool | None = None


class SpotPeriodOut(PublicAnswer):
    """A sale period. ``maps`` and ``email_required`` are only in the list of periods."""

    id: int
    name: str
    sales_open_at: str
    sales_close_at: str
    starts_at: str
    ends_at: str
    price_cents: int
    hold_minutes: int
    fields: list[SpotFieldOut]
    waiver_text: str
    address_required: bool
    attachment_required: bool
    attachment_label: str
    is_active: bool
    pay_later_days: int
    pay_later_instructions: str
    link_name: str
    on_sale: bool
    sales_closed: bool
    residents_only: bool
    household_limit: int
    maps: list[SpotSaleMapOut] | None = None
    # A phone number alone is not enough, because paying later depends on an emailed link.
    email_required: bool | None = None
    map_ids: list[int] | None = None
    has_shown_map: bool | None = None


class SpotPeriodsOut(PublicAnswer):
    periods: list[SpotPeriodOut]


class PublicSpotOut(PublicAnswer):
    id: int
    label: str
    row: int
    col: int
    price_cents: int
    state: str


class PublicSpotGroupOut(PublicAnswer):
    id: int
    label: str
    pos_row: int
    pos_col: int
    spots: list[PublicSpotOut]


class PublicSpotMapOut(PublicAnswer):
    id: int
    name: str
    description: str
    scene_above: str
    scene_below: str
    group_style: str
    groups: list[PublicSpotGroupOut]


class PublicSpotBookingOut(PublicAnswer):
    id: int
    spot_id: int
    spot_label: str
    map_name: str
    price_cents: int
    status: str
    tag_number: str


class PublicSpotOrderOut(PublicAnswer):
    id: int
    order_number: str
    status: str
    payment_status: str
    total_cents: int
    hold_expires_at: str
    # Counted by the server, because the buyer's clock may be wrong. 0 when no hold is running.
    hold_seconds_left: int
    can_extend_hold: bool
    details_complete: bool
    buyer_name: str
    pay_by: str
    # The city's online payment page, while a payment is still owed. "" when it has none.
    payment_url: str
    # The instructions of the sale, or how to pay at city hall when it has none.
    other_ways_to_pay: str
    # Whether the city has such a page, and whether the buyer is emailed the link to it.
    online_payment: bool
    emails_payment_link: bool
    # Paying later waits for the buyer to open the link sent to their email address.
    needs_email_confirmation: bool
    period: SpotPeriodOut
    bookings: list[PublicSpotBookingOut]


class ReleasedOut(PublicAnswer):
    released: bool
