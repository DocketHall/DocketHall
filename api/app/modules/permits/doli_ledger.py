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

"""The building inspector's permit and fee ledger (MN DOLI), and its settings."""
import logging
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from ...civic_time import city_timezone
from ...money import exact, parse_estimate_dollars, round_dollars
from ...rows import Conn, Row
from .fees import compute_permit_ledger_cents, with_quoted_fee
from .report_common import get_city_title

logger = logging.getLogger(__name__)

_Fee = tuple[str, str, int, str, str]  # entry type, description, cents, category, status
_SUMMED = ("valuation", "city_fee", "city_fee_75", "plan_check_fee", "plan_check_fee_75", "surcharge", "paid")

@dataclass
class _Sorted:
    city_cents: int = 0
    plan_cents: int = 0
    surcharge_cents: int = 0
    paid_cents: int = 0
    has_fee_entries: bool = False
    has_surcharge_entry: bool = False


DEFAULT_LEDGER_CONFIG = {
    "city_fee_split": 0.75,
    "plan_check_split": 0.75,
    "surcharge_rate": 0.0005,
    "min_surcharge": 1.0,
    "include_contractor_license": False,
    "include_valuation": True,
    "include_city_fee_split": True,
    "include_plan_check": True,
    "include_plan_check_split": True,
    "include_surcharge": True,
    "include_paid": True,
    "include_date_finaled": True,
}


class LedgerConfigIn(BaseModel):
    city_fee_split: float = Field(default=0.75, ge=0.0, le=1.0, allow_inf_nan=False)
    plan_check_split: float = Field(default=0.75, ge=0.0, le=1.0, allow_inf_nan=False)
    surcharge_rate: float = Field(default=0.0005, ge=0.0, le=0.1, allow_inf_nan=False)
    min_surcharge: float = Field(default=1.0, ge=0.0, le=500.0, allow_inf_nan=False)
    include_contractor_license: bool = False
    include_valuation: bool = True
    include_city_fee_split: bool = True
    include_plan_check: bool = True
    include_plan_check_split: bool = True
    include_surcharge: bool = True
    include_paid: bool = True
    include_date_finaled: bool = True


def normalize_ledger_config(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    def _clamp_float(key: str, default: float, hi: float) -> float:
        try:
            v = float(src.get(key, default))
        except (TypeError, ValueError):
            return default
        return max(0.0, min(hi, v))
    return {
        "city_fee_split": _clamp_float("city_fee_split", 0.75, 1.0),
        "plan_check_split": _clamp_float("plan_check_split", 0.75, 1.0),
        "surcharge_rate": _clamp_float("surcharge_rate", 0.0005, 0.1),
        "min_surcharge": _clamp_float("min_surcharge", 1.0, 500.0),
        "include_contractor_license": bool(src.get("include_contractor_license", False)),
        "include_valuation": bool(src.get("include_valuation", True)),
        "include_city_fee_split": bool(src.get("include_city_fee_split", True)),
        "include_plan_check": bool(src.get("include_plan_check", True)),
        "include_plan_check_split": bool(src.get("include_plan_check_split", True)),
        "include_surcharge": bool(src.get("include_surcharge", True)),
        "include_paid": bool(src.get("include_paid", True)),
        "include_date_finaled": bool(src.get("include_date_finaled", True)),
    }


def _load_ledger_config(conn: Conn) -> dict:
    try:
        with conn.transaction():
            row = conn.execute("SELECT ledger_config FROM permit_portal_settings WHERE id = 1").fetchone()
        return normalize_ledger_config(row["ledger_config"] if row else None)
    except Exception:
        logger.warning("Could not read the ledger settings; using the defaults", exc_info=True)
        return dict(DEFAULT_LEDGER_CONFIG)


def _period(year: int, quarter: int | None, tz: ZoneInfo) -> tuple[datetime, datetime, str]:
    """The first moment of the year or quarter, the first moment afterward, and its name."""
    if not quarter:
        return datetime(year, 1, 1, tzinfo=tz), datetime(year + 1, 1, 1, tzinfo=tz), f"{year} Annual"
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 3
    start_date = datetime(year, start_month, 1, tzinfo=tz)
    end_date = datetime(year + 1, 1, 1, tzinfo=tz) if end_month > 12 else datetime(year, end_month, 1, tzinfo=tz)
    return start_date, end_date, f"{year} Q{quarter}"


def _issued_permits(conn: Conn, start_date: datetime, end_date: datetime) -> list[Row]:
    return conn.execute(
        """
        SELECT p.id, p.permit_number, p.permit_type_name, p.applicant_name,
               p.contractor_name, p.contractor_license, p.property_address,
               COALESCE(p.issued_at, p.created_at) AS eff_date,
               p.estimated_value, p.fee_amount, p.payment_status,
               p.closed_at
        FROM permits p
        WHERE (p.status IN ('issued', 'closed') OR p.issued_at IS NOT NULL)
          AND COALESCE(p.issued_at, p.created_at) >= %s
          AND COALESCE(p.issued_at, p.created_at) < %s
        ORDER BY COALESCE(p.issued_at, p.created_at) ASC, p.id ASC
        """,
        (start_date, end_date),
    ).fetchall()


def _fees_by_permit(conn: Conn, permit_ids: list[int]) -> dict[int, list[_Fee]]:
    fees: dict[int, list[_Fee]] = {}
    if permit_ids:
        f_rows = conn.execute(
            "SELECT permit_id, entry_type, description, amount_cents, category, status "
            "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",
            (permit_ids,),
        ).fetchall()
        for row in f_rows:
            fees.setdefault(row["permit_id"], []).append((
                row["entry_type"] or "", row["description"] or "", int(row["amount_cents"] or 0),
                row["category"] or "other", row["status"] or "",
            ))
    return fees


def _sort_entries(entries: list[_Fee]) -> _Sorted:
    """Add up a permit's entries as city fee, plan check, surcharge and money paid."""
    total = _Sorted()
    for etype, desc, cents, category, _status in entries:
        dl = desc.lower()
        if etype == "payment":
            total.paid_cents += cents
        elif etype == "refund":
            total.paid_cents -= cents
        elif etype == "adjustment":
            total.city_cents += cents
        elif etype == "fee":
            total.has_fee_entries = True
            # The category decides. The description is only a fallback for entries saved under the
            # entry form's default categories.
            if category not in ("state_surcharge", "base_permit") and "plan" in dl and ("check" in dl or "ck" in dl or "review" in dl):
                total.plan_cents += cents
            elif category == "state_surcharge" or (category in ("other", "consultant") and ("surcharge" in dl or "doli" in dl)):
                total.surcharge_cents += cents
                total.has_surcharge_entry = True
            else:
                total.city_cents += cents
    return total


def _surcharge(cfg: dict, sums: _Sorted, valuation: float, city_fee: float, plan_ck: float) -> float:
    if sums.has_surcharge_entry:
        return round(sums.surcharge_cents / 100.0, 2)
    if cfg["surcharge_rate"] > 0 and valuation > 0:
        return max(cfg["min_surcharge"], round_dollars(exact(valuation) * exact(cfg["surcharge_rate"])))
    if cfg["surcharge_rate"] > 0 and (city_fee > 0 or plan_ck > 0):
        return round(cfg["min_surcharge"], 2)
    return 0.0


def _ledger_row(r: Row, entries: list[_Fee], cfg: dict, tz: ZoneInfo) -> dict:
    cont_name = r["contractor_name"]
    eff_dt = r["eff_date"]
    fee_amt = r["fee_amount"]
    pay_st = r["payment_status"]
    closed_dt = r["closed_at"]
    valuation = round(parse_estimate_dollars(r["estimated_value"]), 2)

    sums = _sort_entries(entries)
    city_fee = round(sums.city_cents / 100.0, 2) if sums.has_fee_entries else round(parse_estimate_dollars(fee_amt), 2)
    plan_ck = round(sums.plan_cents / 100.0, 2)
    surcharge = _surcharge(cfg, sums, valuation, city_fee, plan_ck)
    city_75 = round_dollars(exact(city_fee) * exact(cfg["city_fee_split"]))
    plan_75 = round_dollars(exact(plan_ck) * exact(cfg["plan_check_split"]))
    ledger = compute_permit_ledger_cents(with_quoted_fee(
        [{"entry_type": e[0], "amount_cents": e[2], "status": e[4]} for e in entries], fee_amt, pay_st,
    ))
    # Staff can mark a permit paid without recording a payment entry.
    marked_paid = (pay_st or "").lower() == "paid" and not any(e[0] in ("payment", "refund") for e in entries)
    is_paid = marked_paid or (ledger["payments_cents"] > 0 and ledger["balance_due_cents"] == 0)
    if sums.paid_cents > 0:
        paid = round(sums.paid_cents / 100.0, 2)
    elif marked_paid:
        paid = round(city_fee + plan_ck + surcharge, 2)
    else:
        paid = 0.0

    return {
        "permit_number": r["permit_number"],
        "permit_type": r["permit_type_name"],
        "name": cont_name.strip() or r["applicant_name"].strip(),
        "contractor_name": cont_name.strip(),
        "contractor_license": r["contractor_license"].strip(),
        "project_address": r["property_address"].strip(),
        "date_issued": eff_dt.astimezone(tz).strftime("%Y-%m-%d") if eff_dt else "",
        "date_finaled": closed_dt.astimezone(tz).strftime("%Y-%m-%d") if closed_dt else "",
        "valuation": valuation,
        "city_fee": city_fee,
        "city_fee_75": city_75,
        "plan_check_fee": plan_ck,
        "plan_check_fee_75": plan_75,
        "surcharge": surcharge,
        "paid": paid,
        "is_paid": is_paid,
        "paid_mark": "x" if is_paid else "",
    }


def _ledger_totals(rows: list[dict]) -> dict:
    sums = dict.fromkeys(_SUMMED, 0.0)
    for row in rows:
        for key in _SUMMED:
            sums[key] += row[key]
    totals = {key: round(value, 2) for key, value in sums.items()}
    totals["total_inspector_fees"] = round(sums["city_fee_75"] + sums["plan_check_fee_75"], 2)
    return totals


def build_doli_report(conn: Conn, year: int, quarter: int | None = None) -> dict:
    cfg = _load_ledger_config(conn)
    tz = city_timezone(conn)
    q = quarter if quarter in (1, 2, 3, 4) else None
    start_date, end_date, period_label = _period(year, q, tz)
    city_title = get_city_title(conn)
    rows = _issued_permits(conn, start_date, end_date)
    fees = _fees_by_permit(conn, [r["id"] for r in rows])
    out_rows = [_ledger_row(r, fees.get(r["id"], []), cfg, tz) for r in rows]
    return {
        "city_title": city_title,
        "year": year,
        "quarter": q,
        "period_label": period_label,
        "config": cfg,
        "rows": out_rows,
        "totals": _ledger_totals(out_rows),
    }
