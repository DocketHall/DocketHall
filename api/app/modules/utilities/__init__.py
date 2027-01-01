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

"""Utility Billing module definition."""
from ...registry.module_parts import TableLink
from ...registry.payable import BilledAccounts, BillKind
from ...payments.sample import add_sample
from ...registry.module_parts import BackupTable, Billing, PublicCard, PublicSite
from ...registry import CivicModule
from ...schema_changes.migration import Folded
from . import balances, billing, routes, schema, statement_pdfs, tools
from .address_records import ADDRESS_RECORDS

BACKUP_TABLES: list[BackupTable] = [
    (
        "utility_billing_settings",
        [
            "id", "utility_name", "utility_address_line1", "utility_address_line2",
            "billing_phone", "water_emergency_phone", "sewer_emergency_phone",
            "payable_to", "remit_to_name", "remit_to_address_line1", "remit_to_address_line2",
            "promo_notice", "late_fee_mode", "late_penalty_pct", "late_fee_flat_cents", "late_fee_grace_days",
            "tax_cert_min_balance_cents", "tax_cert_cutoff_month", "tax_cert_admin_fee_cents", "tax_cert_county_name",
            "water_rate_per_unit", "water_unit_divisor", "water_min_charge_cents", "water_tiers",
            "sewer_rate_per_unit", "sewer_unit_divisor", "sewer_min_charge_cents", "fixed_charges",
            "gl_account_code", "updated_at", "outside_rates", "water_zero_ok", "sewer_zero_ok",
        ],
        {"water_tiers", "fixed_charges", "outside_rates"},
        False,
    ),
    (
        "utility_accounts",
        [
            "id", "account_number", "customer_name", "customer_email",
            "mailing_address_line1", "mailing_address_line2",
            "mailing_city", "mailing_state", "mailing_zip", "paperless_only",
            "service_address",
            "billing_cycle", "meter_id", "last_read_date", "last_read_value",
            "previous_balance_cents", "gl_account_code", "notes",
            "status", "parcel_id", "opened_at", "closed_at", "transferred_from_account_id",
            "tax_certified_year", "tax_certified_at", "created_at", "updated_at", "applicant_user_id",
            "outside_city",
        ],
        set(),
        True,
    ),
    (
        "utility_tax_certifications",
        [
            "id", "tax_year", "account_id", "account_number", "parcel_id", "service_address",
            "customer_name", "account_status", "balance_cents", "admin_fee_cents",
            "certified_by", "certified_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="utilities",
    name="Utility Billing",
    description="Water, sewer, and trash utility accounts, batch CSV statements, late-fee aging, and online payment.",
    position=100,
    routers=[routes.router],
    tables=schema.TABLES,
    add_defaults=schema.add_defaults,
    folded=(Folded(("0001", "0002", "0003"), None),),
    backup_tables=BACKUP_TABLES,
    permissions=[
        {"key": "utilities.manage", "label": "Manage Utility Accounts & Billing Statements"},
    ],
    features=[
        {"key": "late_fees", "label": "Utility Late Fees", "description": "Charge late fees on overdue utility bills, by hand or automatically.", "default": True, "routes": [r"^/api/utilities/apply-late-fees$"]},
        {"key": "csv_import", "label": "Batch CSV Statement Import", "description": "Bulk-import monthly utility billing cycles from CSV.", "default": True, "routes": [r"^/api/utilities/(import-csv|csv-template)$"]},
    ],
    nav_groups=[
        {
            "id": "utilities-staff",
            "label": "Utility Billing",
            "section_title": "Staff",
            "permission": "utilities.manage",
            "items": [
                {"section": "utilities-manage/accounts", "label": "Accounts & Transfers", "permission": "utilities.manage"},
                {"section": "utilities-manage/batch", "label": "Meter Reader & Billing", "permission": "utilities.manage"},
                {"section": "utilities-manage/delinquency", "label": "Late Fees & Tax Roll", "permission": "utilities.manage"},
                {"section": "utilities-manage/rates", "label": "Rates & City Rules", "permission": "utilities.manage"},
                {"section": "utilities-manage/ledger", "label": "Statements & Ledger", "permission": "utilities.manage"},
            ],
        },
        {
            "id": "utilities-resident",
            "label": "Utility Bills",
            "section_title": "Member",
            "items": [
                {"section": "my-account/bills", "label": "My Bills & Citations", "icon": "utilities"},
                {"section": "utilities-pay", "label": "Pay Utility Bill", "icon": "utilities", "href": "/utilities"},
            ],
        },
    ],
    rate_limits=[
        ("POST", "/api/utilities/accounts/apply", 15, 300),
        ("POST", "/api/utilities/mail-webhook", 60, 60),
    ],
    public=PublicSite(cards=(PublicCard("utilities"),)),
    billing=Billing(
        bill_kinds=(
            BillKind(
                "utility",
                module="utilities",
                label="Utility",
                number_prefix="UTIL",
                permission="utilities.manage",
                ledger_route="utilities-manage/ledger",
                public_card="utilities",
                amount_is_proof=True,
                late_fee_feature="late_fees",
                late_fee_rule=billing.late_fee_rule,
                import_feature="csv_import",
                accounts=BilledAccounts(
                    find=balances.find_account, lock=balances.lock_utility_accounts, carry_forward=balances.carry_charge_forward,
                    balance_cents=balances.balance_cents, number_of=balances.number_of,
                ),
                print_statement=statement_pdfs.render_utility_statement_pdf,
            ),
        ),
    ),
    offers=(ADDRESS_RECORDS,),
    table_links=(
        TableLink("municipal_bills", "utility_account_id", "utility_accounts"),
        TableLink("utility_statements", "carried_from", "utility_accounts"),
    ),
    add_samples=add_sample,
    assistant_tools=tools.TOOLS,
)
