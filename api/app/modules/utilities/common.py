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

"""Utility billing row shapes and the staff permission."""

from decimal import Decimal

from fastapi import Depends

from ...values.dates import day_text
from ...auth.sessions import require_permission


_SETTINGS_COLS = (
    "utility_name, utility_address_line1, utility_address_line2, "
    "billing_phone, water_emergency_phone, sewer_emergency_phone, "
    "payable_to, remit_to_name, remit_to_address_line1, remit_to_address_line2, "
    "promo_notice, late_fee_mode, late_penalty_pct, late_fee_flat_cents, late_fee_grace_days, "
    "tax_cert_min_balance_cents, tax_cert_cutoff_month, tax_cert_admin_fee_cents, tax_cert_county_name, "
    "water_rate_per_unit, water_unit_divisor, water_min_charge_cents, water_tiers, "
    "sewer_rate_per_unit, sewer_unit_divisor, sewer_min_charge_cents, fixed_charges, gl_account_code, outside_rates, "
    "water_zero_ok, sewer_zero_ok"
)


_ACCOUNT_COLS = (
    "id, account_number, customer_name, customer_email, "
    "mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only, "
    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, "
    "previous_balance_cents, gl_account_code, notes, "
    "status, parcel_id, opened_at, closed_at, transferred_from_account_id, "
    "tax_certified_year, tax_certified_at, created_at, updated_at, outside_city"
)


OUTSIDE = "Outside the city"
INSIDE = "Inside the city"


def to_decimal(val) -> Decimal:
    try:
        d = Decimal(str(val or 0))
        return d if d.is_finite() else Decimal("0")
    except (ArithmeticError, TypeError, ValueError):
        return Decimal("0")


def require_utilities_staff(user: dict = Depends(require_permission("utilities.manage", "billing.manage"))) -> dict:
    return user


def row_to_settings(r) -> dict:
    """The settings as the form shows them: amounts and rates in dollars."""
    return {
        "utility_name": r["utility_name"] or "",
        "utility_address_line1": r["utility_address_line1"] or "",
        "utility_address_line2": r["utility_address_line2"] or "",
        "billing_phone": r["billing_phone"] or "",
        "water_emergency_phone": r["water_emergency_phone"] or "",
        "sewer_emergency_phone": r["sewer_emergency_phone"] or "",
        "payable_to": r["payable_to"] or "",
        "remit_to_name": r["remit_to_name"] or "",
        "remit_to_address_line1": r["remit_to_address_line1"] or "",
        "remit_to_address_line2": r["remit_to_address_line2"] or "",
        "promo_notice": r["promo_notice"] or "",
        "late_fee_mode": r["late_fee_mode"],
        "late_penalty_pct": float(r["late_penalty_pct"] or 0),
        "late_fee_flat": r["late_fee_flat_cents"] / 100,
        "late_fee_grace_days": int(r["late_fee_grace_days"] or 0),
        "tax_cert_min_balance": r["tax_cert_min_balance_cents"] / 100,
        "tax_cert_cutoff_month": int(r["tax_cert_cutoff_month"] or 11),
        "tax_cert_admin_fee": r["tax_cert_admin_fee_cents"] / 100,
        "tax_cert_county_name": r["tax_cert_county_name"] or "",
        "water_rate_per_unit": float(r["water_rate_per_unit"] or 0),
        "water_unit_divisor": float(r["water_unit_divisor"] or 1000),
        "water_min_charge": r["water_min_charge_cents"] / 100,
        "water_tiers": r["water_tiers"] if isinstance(r["water_tiers"], list) else [],
        "sewer_rate_per_unit": float(r["sewer_rate_per_unit"] or 0),
        "sewer_unit_divisor": float(r["sewer_unit_divisor"] or 1000),
        "sewer_min_charge": r["sewer_min_charge_cents"] / 100,
        "fixed_charges": r["fixed_charges"] if isinstance(r["fixed_charges"], list) else [],
        "gl_account_code": r["gl_account_code"] or "4000-UTIL",
        "outside_rates": r["outside_rates"],
        "water_zero_ok": r["water_zero_ok"],
        "sewer_zero_ok": r["sewer_zero_ok"],
    }


def row_to_account(r) -> dict:
    return {
        "id": r["id"],
        "account_number": r["account_number"],
        "customer_name": r["customer_name"],
        "customer_email": r["customer_email"],
        "mailing_address_line1": r["mailing_address_line1"],
        "mailing_address_line2": r["mailing_address_line2"],
        "mailing_city": r["mailing_city"],
        "mailing_state": r["mailing_state"],
        "mailing_zip": r["mailing_zip"],
        "paperless_only": bool(r["paperless_only"]),
        "service_address": r["service_address"],
        "billing_cycle": r["billing_cycle"],
        "meter_id": r["meter_id"],
        "last_read_date": day_text(r["last_read_date"]),
        "last_read_value": float(r["last_read_value"] or 0),
        "previous_balance": r["previous_balance_cents"] / 100,
        "previous_balance_cents": r["previous_balance_cents"],
        "gl_account_code": r["gl_account_code"],
        "notes": r["notes"],
        "status": r["status"] or "active",
        "parcel_id": r["parcel_id"] or "",
        "opened_at": r["opened_at"].isoformat() if r["opened_at"] else None,
        "closed_at": r["closed_at"].isoformat() if r["closed_at"] else None,
        "transferred_from_account_id": r["transferred_from_account_id"],
        "tax_certified_year": r["tax_certified_year"],
        "tax_certified_at": r["tax_certified_at"].isoformat() if r["tax_certified_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "outside_city": r["outside_city"],
    }
