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

"""Pick-a-Spot: residents choose numbered spots from a diagram and pay for them.

A module made for one city. ``docs/SPOT_RESERVATIONS_DESIGN.md`` describes it, and the web pages are in
``web/src/modules/spots``.
"""
from ...registry.module_parts import Account, AccountList, BackupTable, Billing, Files, Jobs, PublicSite, SoldPermits, StoredFiles, TableLink
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from ...text.search_words import SERVICE
from . import account, fee_lines, migrations, orders, routes, schema, search, tools
from .online_payments import SPOT_PAYMENTS
from .reconciliation import SPOT_FEE_LINES

BACKUP_TABLES: list[BackupTable] = [
    (
        "spot_maps",
        ["id", "name", "description", "permit_type_id", "is_active", "sort_order", "created_at", "scene_above", "scene_below", "group_style", "waitlist"],
        set(),
        True,
    ),
    (
        "spot_groups",
        ["id", "map_id", "label", "pos_row", "pos_col", "price_cents"],
        set(),
        True,
    ),
    (
        "spots",
        ["id", "map_id", "group_id", "label", "row_num", "col_num", "is_blocked"],
        set(),
        True,
    ),
    (
        "spot_periods",
        ["id", "name", "sales_open_at", "starts_at", "ends_at", "price_cents", "hold_minutes", "fields", "waiver_text", "address_required", "attachment_required", "attachment_label", "is_active", "created_at", "pay_later_days", "pay_later_instructions", "link_name", "sales_close_at", "residents_only", "household_limit", "renewals_from_id", "renewals_until", "renewals_most_seasons"],
        {"fields"},
        True,
    ),
    (
        "spot_period_maps",
        ["id", "period_id", "map_id"],
        set(),
        True,
    ),
    (
        "spot_orders",
        ["id", "order_number", "period_id", "buyer_name", "buyer_email", "buyer_phone", "buyer_address", "total_cents", "status", "payment_status", "payment_method", "payment_ref", "hold_expires_at", "attachment_key", "attachment_name", "waiver_text", "waiver_accepted_at", "details_completed_at", "created_by", "created_at", "paid_at", "client_key", "confirm_token_hash", "household_key", "price_reason"],
        set(),
        True,
    ),
    (
        "spot_bookings",
        ["id", "order_id", "spot_id", "starts_at", "ends_at", "answers", "price_cents", "refunded_cents", "status", "tag_number", "permit_id", "created_at"],
        {"answers"},
        True,
    ),
    (
        "spot_waitlist",
        ["id", "map_id", "name", "email", "phone", "note", "staff_note", "joined_on", "offered_period_id", "offered_spot_id", "offered_until", "created_at"],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="spots",
    name="Pick-a-Spot Reservations",
    description="Sell numbered spots from a diagram, such as storage racks, pavilions or seats.",
    position=85,
    city_only=True,
    routers=[routes.router],
    tables=schema.TABLES,
    migrations=migrations.MIGRATIONS,
    table_links=(
        TableLink("spot_maps", "permit_type_id", "permit_types"), TableLink("spot_bookings", "permit_id", "permits"),
    ),
    folded=(Folded(("0001",), None),),
    backup_tables=BACKUP_TABLES,
    permissions=[{"key": "spots.manage", "label": "Manage Pick-a-Spot Reservations"}],
    nav_groups=[
        {
            "id": "spots-staff",
            "label": "Pick-a-Spot",
            "section_title": "Staff",
            "permission": "spots.manage",
            "items": [{"section": "spots", "label": "Pick-a-Spot", "icon": "spots", "permission": "spots.manage"}],
        },
        {
            "id": "spots-resident",
            "label": "Spot Rentals",
            "section_title": "Member",
            "items": [
                {"section": "my-account/spots", "label": "My Spot Rentals", "icon": "spots"},
                {"section": "reserve-spots", "label": "Reserve a Spot", "icon": "spots", "href": "/reserve"},
            ],
        },
    ],
    rate_limits=[
        ("GET", "/api/calendar/spots/public", 120, 60),
        # Many buyers may share one address when sales open. The steps after a hold count apart from new holds.
        ("POST", "/api/calendar/spots/public/orders/*/details", 120, 300),
        ("POST", "/api/calendar/spots/public/orders/*/pay-later", 120, 300),
        ("POST", "/api/calendar/spots/public/orders/*/extend", 120, 300),
        ("POST", "/api/calendar/spots/public/orders", 60, 300),
        ("POST", "/api/calendar/spots/public/confirm", 60, 300),
    ],
    # The attachment, sent with the order number (8 MB files). nginx_rate_limits.conf has a limit for it too.
    public_uploads=[(r"^/api/calendar/spots/public/orders/[^/]+/details/?$", 9 * 1024 * 1024)],
    account=Account(lists=(AccountList("spot_orders", account.account_orders, account.order_totals),)),
    public=PublicSite(search=search.search, search_tier=SERVICE, fees=fee_lines.fees),
    assistant_tools=tools.TOOLS,
    billing=Billing(
        payables=SPOT_PAYMENTS,
        fee_lines=SPOT_FEE_LINES,
        sold_permits=SoldPermits(types=orders.spot_sold_permit_types, permits=orders.permits_sold),
    ),
    files=Files(
        stored=(StoredFiles("spot_orders", "attachment_key", "Spot reservation {label}", "order_number"),),
    ),
    jobs=Jobs(daily={"abandoned_attachments": orders.delete_abandoned_attachments}),
)
