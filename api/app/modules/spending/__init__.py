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

from ...registry import CivicModule
from ...registry.module_parts import BackupTable
from . import claims, migrations, payments, routes, schema, tools

BACKUP_TABLES: list[BackupTable] = [
    (
        "spending_approvals",
        ["id", "purpose", "vendor", "account_code", "code", "ends_on", "status", "created_by", "created_at", "updated_at"],
        set(),
        True,
    ),
    (
        "spending_decisions",
        ["id", "approval_id", "decided_on", "reference", "limit_cents", "month_limit_cents", "quarter_limit_cents", "created_by", "created_at"],
        set(),
        True,
    ),
    (
        "spending_invoices",
        [
            "id", "approval_id", "number", "invoiced_on", "amount_cents", "note", "permit_number", "past_reason",
            "created_by", "created_at",
        ],
        set(),
        True,
    ),
    (
        "spending_payments",
        ["id", "number", "paid_on", "vendor", "description", "voided", "amount_cents", "accounts", "created_by", "created_at"],
        {"accounts"},
        True,
    ),
    (
        "spending_claims",
        [
            "id", "number", "claimed_on", "vendor", "description", "check_number", "approved", "voided", "amount_cents", "accounts",
            "invoice_id", "created_by", "created_at",
        ],
        {"accounts"},
        True,
    ),
]

MODULE = CivicModule(
    id="spending",
    name="Spending Approvals",
    description="Keep what the council approved for a purpose and a vendor, the invoices against it, and what is left. It is not accounting: it holds no funds and makes no payments.",
    position=120,
    starts_on=False,
    routers=[routes.router, claims.router, payments.router],
    tables=schema.TABLES,
    migrations=migrations.MIGRATIONS,
    backup_tables=BACKUP_TABLES,
    assistant_tools=tools.TOOLS,
    permissions=[
        {"key": "spending.manage", "label": "Manage Spending Approvals & Their Invoices"},
        {"key": "spending.view", "label": "View Spending Approvals"},
    ],
    nav_groups=[
        {
            "id": "spending-staff",
            "label": "Spending Approvals",
            "section_title": "Staff",
            "permission": "spending.view",
            "items": [
                {"section": "spending", "label": "Spending Approvals", "permission": "spending.view"},
                {"section": "claims", "label": "Claims", "permission": "spending.view"},
                {"section": "checks", "label": "Checks Compared", "permission": "spending.view"},
            ],
        },
    ],
)
