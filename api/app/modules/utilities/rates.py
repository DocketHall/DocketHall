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

"""The rate schedule, late fee rules and charge calculation."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from ...values.bounded_types import ListedPhone, RequiredText
from ...audit import record_audit
from ...db import pool
from ...values.money import format_cents, percent_of, read_signed_cents, to_cents
from ...saving.writes import NOW, update_row
from .common import OUTSIDE, _SETTINGS_COLS, to_decimal, require_utilities_staff, row_to_settings
from .staff_answers import UtilityCalculationOut, UtilitySettingsOut


settings_router = APIRouter()
calculate_router = APIRouter()

LATE_FEE_MODES = ("percent", "flat", "both")


def _setting_cents(settings: dict, name: str) -> int:
    """The cents of an amount that the settings give in dollars."""
    return to_cents(to_decimal(settings.get(name)))


def late_fee_on(settings: dict, total_cents: int) -> int:
    """Late fee, in cents, that the city's rules add to an unpaid total."""
    if total_cents <= 0:
        return 0
    mode = settings.get("late_fee_mode") or "percent"
    flat = _setting_cents(settings, "late_fee_flat") if mode in ("flat", "both") else 0
    return flat + (percent_of(total_cents, to_decimal(settings.get("late_penalty_pct"))) if mode != "flat" else 0)


def late_fee_label(settings: dict) -> str:
    """Wording for the statement, e.g. "$15.00 + 5% late payment penalty"."""
    mode = settings.get("late_fee_mode") or "percent"
    flat = format_cents(_setting_cents(settings, "late_fee_flat"))
    pct = f"{to_decimal(settings.get('late_penalty_pct') or 0).normalize():f}%"
    amount = {"flat": flat, "both": f"{flat} + {pct}"}.get(mode, pct)
    return f"{amount} late payment penalty"


class RatesMissing(ValueError):
    """Usage cannot be charged with the rates as they are."""


class OutsideRatesMissing(RatesMissing):
    """An account outside the city cannot be charged until the city enters the rates for it."""

    def __init__(self) -> None:
        super().__init__("No rates are entered for accounts outside the city. Enter them on the Rates & City Rules screen first.")


class ZeroRate(RatesMissing):
    """Usage would be billed at nothing, which the city has not said it wants."""

    def __init__(self, service: str, used: Decimal, *, outside_city: bool) -> None:
        where = " for accounts outside the city" if outside_city else ""
        super().__init__(
            f"The {service} rate{where} is $0, so {used.normalize():,f} units used would not be charged. Enter the rate on the "
            f"Rates & City Rules screen, or, if this is free, check “A $0 {service} charge is correct” there."
        )


def rates_for(settings: dict, *, outside_city: bool) -> dict:
    """The settings with the rates of one side of the city limits. Never falls back to the other side's."""
    if not outside_city:
        return settings
    if not settings.get("outside_rates"):
        raise OutsideRatesMissing
    return {**settings, **settings["outside_rates"]}


def _divisor(settings: dict, key: str) -> Decimal:
    divisor = to_decimal(settings.get(key) or 1000)
    return divisor if divisor > 0 else Decimal("1")


def _tiered_water_charge(tiers: list, consumption: Decimal, divisor: Decimal) -> Decimal:
    charge = Decimal("0")
    remaining = consumption
    prev_cap = Decimal("0")
    for tier in tiers:
        if remaining <= 0:
            break
        rate = to_decimal(tier.get("rate") or tier.get("rate_per_unit") or 0)
        up_to_raw = tier.get("up_to")
        if up_to_raw is None or str(up_to_raw).strip() == "":
            billable = remaining
        else:
            cap = max(Decimal("0"), to_decimal(up_to_raw) - prev_cap)
            billable = min(remaining, cap)
            prev_cap = to_decimal(up_to_raw)
        charge += (billable / divisor) * rate
        remaining -= billable
    return charge


def _water_charge(settings: dict, consumption: Decimal) -> int:
    """In cents: by tier when the city has tiers, never below the minimum."""
    divisor = _divisor(settings, "water_unit_divisor")
    tiers = settings.get("water_tiers") or []
    if tiers:
        charge = _tiered_water_charge(tiers, consumption, divisor)
    else:
        charge = (consumption / divisor) * to_decimal(settings.get("water_rate_per_unit") or 0)
    return max(to_cents(charge), _setting_cents(settings, "water_min_charge"))


def _charges_nothing(settings: dict, service: str) -> bool:
    """Whether neither a rate nor a minimum is set. Some tiers may be free, as when a first amount is included."""
    tiers = (settings.get("water_tiers") or []) if service == "water" else []
    rates = [tier.get("rate") or tier.get("rate_per_unit") for tier in tiers] or [settings.get(f"{service}_rate_per_unit")]
    return not any(to_decimal(amount) > 0 for amount in (*rates, settings.get(f"{service}_min_charge")))


def _refuse_zero_rates(settings: dict, used: dict[str, Decimal], *, outside_city: bool) -> None:
    for service, amount in used.items():
        if amount > 0 and not settings.get(f"{service}_zero_ok") and _charges_nothing(settings, service):
            raise ZeroRate(service, amount, outside_city=outside_city)


def _charge_lines(settings: dict, water_consumption: Decimal, sewer_consumption: Decimal) -> list[dict]:
    """The statement's lines: water, sewer usage, the sewer minimum, then the fixed charges."""
    water_charge = _water_charge(settings, water_consumption)
    s_div = _divisor(settings, "sewer_unit_divisor")
    sewer_usage = to_cents((sewer_consumption / s_div) * to_decimal(settings.get("sewer_rate_per_unit") or 0))
    sewer_min = _setting_cents(settings, "sewer_min_charge")

    line_items: list[dict] = []
    if water_charge > 0 or to_decimal(settings.get("water_rate_per_unit") or 0) > 0 or settings.get("water_tiers"):
        line_items.append({"label": "WATER CONSUMPTION", "amount": format_cents(water_charge)})
    if sewer_usage > 0 or to_decimal(settings.get("sewer_rate_per_unit") or 0) > 0:
        line_items.append({"label": "SEWER CONSUMPTION", "amount": format_cents(sewer_usage)})
    if sewer_min > 0:
        line_items.append({"label": "SEWER MIN CHARGE", "amount": format_cents(sewer_min)})

    for fc in settings.get("fixed_charges") or []:
        lbl = str(fc.get("label") or "").strip()
        amt = to_cents(to_decimal(fc.get("amount")))
        if lbl and amt != 0:
            line_items.append({"label": lbl, "amount": format_cents(amt)})
    return line_items


def line_items_total(line_items: list[dict]) -> int:
    """What charge lines add up to, in cents. A credit takes off."""
    return sum(read_signed_cents(item["amount"]) or 0 for item in line_items)


def use_credit(total: int, previous_balance: int) -> tuple[int, int]:
    """The cents that are due, and the credit that is left when the account had more of it than the charges come to.

    A total below zero for any other reason, such as a payment typed too large, is given back as it is.
    """
    if total >= 0:  # harmless: at exactly nothing, both answers are nothing due and no credit
        return total, 0
    return (0, -total) if previous_balance <= total else (total, 0)


def off_typed(payments_cents: int, adjustments_cents: int) -> int:
    """What was typed on a statement to take off it. An adjustment above zero is a charge."""
    return payments_cents - min(0, adjustments_cents)


def credit_note(credit_left_cents: int) -> dict:
    """What the statement says about credit that it did not use up."""
    return {"credit_left_display": format_cents(credit_left_cents)} if credit_left_cents else {}


def calculate_utility_charges(
    settings: dict,
    *,
    outside_city: bool,
    water_consumption: float,
    sewer_consumption: float | None = None,
    previous_balance_cents: int = 0,
    payments_cents: int = 0,
    adjustments_cents: int = 0,
    rates_used: bool = True,
) -> dict:
    """Compute itemized water, sewer, and fixed charges from the rates for the account's side of the city limits.

    Raises ``RatesMissing`` when usage would go uncharged by mistake. ``rates_used`` is False when typed charges
    take the place of these.
    """
    settings = rates_for(settings, outside_city=outside_city)
    w_cons = max(Decimal("0"), to_decimal(water_consumption))
    s_cons = w_cons if sewer_consumption is None else max(Decimal("0"), to_decimal(sewer_consumption))
    if rates_used:
        _refuse_zero_rates(settings, {"water": w_cons, "sewer": s_cons}, outside_city=outside_city)
    line_items = _charge_lines(settings, w_cons, s_cons)

    current_charges = line_items_total(line_items)
    total_due, credit_left = use_credit(
        previous_balance_cents - payments_cents + adjustments_cents + current_charges, previous_balance_cents
    )

    return {
        "outside_city": outside_city,
        "line_items": line_items,
        "current_charges_cents": current_charges,
        "current_charges_display": format_cents(current_charges),
        "total_due_cents": total_due,
        "total_due_display": format_cents(total_due),
        "credit_left_cents": credit_left,
        "after_due_date_amount": format_cents(total_due + late_fee_on(settings, total_due)),
        "previous_balance_display": format_cents(previous_balance_cents),
        "payments_display": f"{format_cents(payments_cents)}CR" if payments_cents > 0 else format_cents(0),
        "adjustments_display": format_cents(adjustments_cents) if adjustments_cents else "—",
    }


class WaterTierIn(BaseModel):
    label: str = Field("", max_length=120)
    up_to: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    rate: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    rate_per_unit: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)


class FixedChargeIn(BaseModel):
    label: RequiredText = Field(..., max_length=120)
    amount: float = Field(..., ge=-1_000_000, le=1_000_000, allow_inf_nan=False)


def rates_note(calculated: dict) -> dict:
    """What the statement says about the rates. Nothing for the regular ones."""
    return {"rates_applied": OUTSIDE} if calculated["outside_city"] else {}


MAX_LINE_CENTS = 100_000_000


class LineItemOverrideIn(BaseModel):
    label: RequiredText = Field(..., max_length=120)
    # One charge, or a credit such as "-$5.00". Kept as it is printed.
    amount: float | str = Field(...)

    @field_validator("amount")
    @classmethod
    def _one_amount(cls, value: float | str) -> str:
        try:
            cents = read_signed_cents(value)
        except ValueError:
            raise ValueError("Enter one amount for each line item, such as $1,234.50 or -$5.00") from None
        if cents is None or abs(cents) > MAX_LINE_CENTS:
            raise ValueError("Enter an amount of at most $1,000,000 for each line item")
        return format_cents(cents)


class RateSetIn(BaseModel):
    """Everything an account is charged by. A city can have a second set for accounts outside it."""

    water_rate_per_unit: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    water_unit_divisor: float = Field(default=1000.0, gt=0, le=1_000_000_000, allow_inf_nan=False)
    water_min_charge: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    water_tiers: list[WaterTierIn] = Field(default_factory=list, max_length=50)
    sewer_rate_per_unit: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    sewer_unit_divisor: float = Field(default=1000.0, gt=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_min_charge: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    fixed_charges: list[FixedChargeIn] = Field(default_factory=list, max_length=50)
    water_zero_ok: bool = False
    sewer_zero_ok: bool = False

    def charges_something(self) -> bool:
        usage = [t.rate or t.rate_per_unit or 0 for t in self.water_tiers] or [self.water_rate_per_unit]
        fixed = [charge.amount for charge in self.fixed_charges]
        return any(amount > 0 for amount in (*usage, self.water_min_charge, self.sewer_rate_per_unit, self.sewer_min_charge, *fixed))


class UtilitySettingsIn(RateSetIn):
    utility_name: str = Field("", max_length=200)
    utility_address_line1: str = Field("", max_length=200)
    utility_address_line2: str = Field("", max_length=200)
    billing_phone: ListedPhone = ""
    water_emergency_phone: ListedPhone = ""
    sewer_emergency_phone: ListedPhone = ""
    payable_to: str = Field("", max_length=200)
    remit_to_name: str = Field("", max_length=200)
    remit_to_address_line1: str = Field("", max_length=200)
    remit_to_address_line2: str = Field("", max_length=200)
    promo_notice: str = Field("", max_length=2000)
    late_fee_mode: str = Field("percent", max_length=16)
    late_penalty_pct: float = Field(default=5.0, ge=0, le=100, allow_inf_nan=False)
    late_fee_flat: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    late_fee_grace_days: int = Field(default=0, ge=0, le=90)
    tax_cert_min_balance: float = Field(default=0.0, ge=0, le=10_000_000, allow_inf_nan=False)
    tax_cert_cutoff_month: int = Field(default=11, ge=1, le=12)
    tax_cert_admin_fee: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    tax_cert_county_name: str = Field("", max_length=160)
    gl_account_code: str = Field("4000-UTIL", max_length=64)
    outside_rates: RateSetIn | None = None

    @field_validator("outside_rates")
    @classmethod
    def _refuse_rates_of_nothing(cls, v: RateSetIn | None) -> RateSetIn | None:
        if v and not v.charges_something():
            raise ValueError("Enter at least one rate, minimum or fixed charge for accounts outside the city")
        return v

    @field_validator("late_fee_mode")
    @classmethod
    def _validate_late_fee_mode(cls, v: str) -> str:
        mode = v.strip() or "percent"
        if mode not in LATE_FEE_MODES:
            raise ValueError("Late fee mode must be percent, flat or both")
        return mode


# Entered in dollars, and stored in cents.
_AMOUNTS = {"late_fee_flat", "tax_cert_min_balance", "tax_cert_admin_fee", "water_min_charge", "sewer_min_charge"}


@settings_router.get("/settings", response_model=UtilitySettingsOut, response_model_exclude_unset=True)
def get_utility_settings(_: dict = Depends(require_utilities_staff)):
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    return row_to_settings(r)


@settings_router.put("/settings", response_model=UtilitySettingsOut, response_model_exclude_unset=True)
def update_utility_settings(body: UtilitySettingsIn, user: dict = Depends(require_utilities_staff)):
    updates: dict = {}
    for field in body.model_fields_set:
        value = getattr(body, field)
        if field == "water_tiers":
            value = Jsonb([t.model_dump(exclude_none=True) for t in value])
        elif field == "fixed_charges":
            value = Jsonb([fc.model_dump() for fc in value])
        elif field == "outside_rates":
            value = Jsonb(value.model_dump(exclude_none=True)) if value else None
        elif field == "gl_account_code":
            value = value.strip() or "4000-UTIL"
        elif field in _AMOUNTS:
            updates[f"{field}_cents"] = to_cents(value)
            continue
        elif isinstance(value, str):
            value = value.strip()
        updates[field] = value
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = update_row(conn, "utility_billing_settings", {**updates, "updated_at": NOW}, {"id": 1}, _SETTINGS_COLS, logged=("utility_settings", 1), shown=row_to_settings)
        record_audit(user["username"], "utilities.update_settings", "utility_settings", "1", "Updated utility rates & billing settings", conn=conn)
    return row_to_settings(r)


class CalculatePreviewIn(BaseModel):
    water_consumption: float = Field(default=0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    payments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    adjustments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    outside_city: bool = False


@calculate_router.post("/calculate", response_model=UtilityCalculationOut, response_model_exclude_unset=True)
def preview_utility_calculation(body: CalculatePreviewIn, _: dict = Depends(require_utilities_staff)):
    # audit-exempt: read-only utility charge calculation preview
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    settings = row_to_settings(r)
    try:
        calculated = calculate_utility_charges(
            settings,
            outside_city=body.outside_city,
            water_consumption=body.water_consumption,
            sewer_consumption=body.sewer_consumption,
            previous_balance_cents=to_cents(body.previous_balance),
            payments_cents=to_cents(body.payments),
            adjustments_cents=to_cents(body.adjustments),
        )
    except RatesMissing as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return calculated | {name: calculated[f"{name}_cents"] / 100 for name in ("current_charges", "total_due", "credit_left")}
