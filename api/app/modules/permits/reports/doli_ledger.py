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

from ....values.civic_time import city_timezone
from ....values.money import exact, percent_of, to_cents
from ....db.rows import Conn, Row
from ..fees.totals import permit_fee_totals
from .common import get_city_title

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


def load_ledger_config(conn: Conn) -> dict:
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
               p.estimated_value_cents, p.fee_amount_cents, p.payment_status,
               p.closed_at, p.status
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


def _share(cents: int, part: float) -> int:
    """This part of an amount, such as 0.75 of it."""
    return percent_of(cents, exact(part) * 100)


def surcharge_at_rate(value_cents: int, cfg: dict) -> int:
    """The state surcharge for a project of this value, before any least amount."""
    return _share(value_cents, cfg["surcharge_rate"])


def _surcharge(cfg: dict, sums: _Sorted, value_cents: int, charged_cents: int) -> int:
    """The state surcharge in cents: the one charged, or else what the city's rate comes to."""
    if sums.has_surcharge_entry:
        return sums.surcharge_cents
    if cfg["surcharge_rate"] > 0 and value_cents > 0:
        return max(to_cents(cfg["min_surcharge"]), surcharge_at_rate(value_cents, cfg))
    if cfg["surcharge_rate"] > 0 and charged_cents > 0:
        return to_cents(cfg["min_surcharge"])
    return 0


def _ledger_row(r: Row, entries: list[_Fee], cfg: dict, tz: ZoneInfo) -> dict:
    """One permit of the report, with its amounts in cents."""
    cont_name = r["contractor_name"]
    eff_dt = r["eff_date"]
    closed_dt = r["closed_at"]
    value_cents = r["estimated_value_cents"] or 0

    sums = _sort_entries(entries)
    city_cents = sums.city_cents if sums.has_fee_entries else r["fee_amount_cents"] or 0
    ledger = permit_fee_totals(r, [{"entry_type": e[0], "amount_cents": e[2], "status": e[4]} for e in entries])
    left = ledger["balance_due_cents"] + ledger["not_collected_cents"]  # harmless: one of the two is always 0
    is_paid = ledger["payments_cents"] > 0 and left == 0

    return {
        "permit_number": r["permit_number"],
        "permit_type": r["permit_type_name"],
        "name": cont_name.strip() or r["applicant_name"].strip(),
        "contractor_name": cont_name.strip(),
        "contractor_license": r["contractor_license"].strip(),
        "project_address": r["property_address"].strip(),
        "date_issued": eff_dt.astimezone(tz).strftime("%Y-%m-%d") if eff_dt else "",
        "date_finaled": closed_dt.astimezone(tz).strftime("%Y-%m-%d") if closed_dt else "",
        "valuation": value_cents,
        "city_fee": city_cents,
        "city_fee_75": _share(city_cents, cfg["city_fee_split"]),
        "plan_check_fee": sums.plan_cents,
        "plan_check_fee_75": _share(sums.plan_cents, cfg["plan_check_split"]),
        "surcharge": _surcharge(cfg, sums, value_cents, max(city_cents, sums.plan_cents)),
        "paid": max(0, sums.paid_cents),
        "is_paid": is_paid,
        "paid_mark": "x" if is_paid else "",
    }


def _ledger_totals(rows: list[dict]) -> dict:
    totals = {key: sum(row[key] for row in rows) for key in _SUMMED}
    return {**totals, "total_inspector_fees": totals["city_fee_75"] + totals["plan_check_fee_75"]}


def _in_dollars(amounts: dict) -> dict:
    """The same with its amounts in dollars, as the report shows them."""
    return {key: value / 100 if key in (*_SUMMED, "total_inspector_fees") else value for key, value in amounts.items()}


def build_doli_report(conn: Conn, year: int, quarter: int | None = None) -> dict:
    cfg = load_ledger_config(conn)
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
        "rows": [_in_dollars(row) for row in out_rows],
        "totals": _in_dollars(_ledger_totals(out_rows)),
    }
