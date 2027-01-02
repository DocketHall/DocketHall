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

"""What is on sale and when: a season, a day, a time slot or a single show."""
from __future__ import annotations

from datetime import datetime, UTC

from psycopg.types.json import Jsonb

from ...refusals import Conflict, NotFound, Refusal
from ...values.dates import box_text, parse_optional_timestamp
from ...people import residency
from ...saving.ask_first import ask_to_delete
from ...audit import record_audit
from ...registry.file_use import remove_unused_files
from ...values.civic_time import city_timezone
from ...db import pool
from ...values.field_errors import field_error
from ...registry.reserve_links import is_link_name
from ...db.rows import Conn, Row
from . import queries
from .links import new_link_name, period_link_name
from .models import PeriodIn
from .orders import expire_holds


def read_moment(value: str, tz, label: str, field: str) -> datetime:
    """A date and time that must be there, as typed by the clock of the city."""
    message = f"{label} must be a date and time"
    parsed = parse_optional_timestamp(value, message, zone=tz, field=field)
    if parsed is None:
        raise field_error(message, field)
    return parsed


def _sales_end(period: Row) -> datetime:
    return min(period["sales_close_at"] or period["ends_at"], period["ends_at"])


def is_on_sale(period: Row, now: datetime) -> bool:
    """Whether residents can start a reservation. One they started in time can still be finished, and staff can always sell."""
    return bool(period["is_active"]) and period["sales_open_at"] <= now < _sales_end(period)


def are_renewals_open(period: Row, now: datetime) -> bool:
    """Whether spots are still kept for those who had them last season, also before sales open."""
    return period["renewals_from_id"] is not None and period["renewals_until"] is not None and now < period["renewals_until"]


def period_dict(conn: Conn, row: Row, tz) -> dict:
    now = datetime.now(UTC)
    return {
        "id": row["id"],
        "name": row["name"],
        "sales_open_at": box_text(row["sales_open_at"], tz),
        "sales_close_at": box_text(row["sales_close_at"], tz) if row["sales_close_at"] else "",
        "starts_at": box_text(row["starts_at"], tz),
        "ends_at": box_text(row["ends_at"], tz),
        "price_cents": row["price_cents"],
        "hold_minutes": row["hold_minutes"],
        "fields": row["fields"] or [],
        "waiver_text": row["waiver_text"],
        "address_required": row["address_required"],
        "attachment_required": row["attachment_required"],
        "attachment_label": row["attachment_label"],
        "is_active": row["is_active"],
        "pay_later_days": row["pay_later_days"],
        "pay_later_instructions": row["pay_later_instructions"],
        "link_name": period_link_name(row["link_name"], row["name"]),
        "residents_only": row["residents_only"],
        "household_limit": row["household_limit"],
        "renewals_from_id": row["renewals_from_id"],
        "renewals_until": box_text(row["renewals_until"], tz) if row["renewals_until"] else "",
        "renewals_most_seasons": row["renewals_most_seasons"],
        "renewals_open": are_renewals_open(row, now),
        "on_sale": is_on_sale(row, now),
        "sales_closed": now >= _sales_end(row),
        "map_ids": queries.maps_of_period(conn, row["id"]),
        "has_shown_map": queries.shows_a_map(conn, row["id"]),
    }


def get_period(conn: Conn, period_id: int) -> Row:
    row = queries.period_row(conn, period_id)
    if not row:
        raise NotFound("Period not found")
    return row


def _load(conn: Conn, period_id: int) -> dict:
    return period_dict(conn, get_period(conn, period_id), city_timezone(conn))


def _link_name(conn: Conn, body: PeriodIn, current: Row | None) -> str:
    link_name = body.link_name.strip().lower()
    if link_name and not is_link_name(link_name):
        raise field_error(
            "Link name may use letters, numbers and single hyphens, and cannot be a facility or program address", "link_name"
        )
    if link_name:
        return link_name
    return period_link_name(current["link_name"], current["name"]) if current else new_link_name(conn, body.name)


def _renewals_until(conn: Conn, body: PeriodIn, current: Row | None, opens: datetime, starts: datetime, ends: datetime, tz) -> datetime | None:
    """Until when spots are kept for last season's holders. None when they are not."""
    if body.renewals_from_id is None:
        if body.renewals_until.strip() or body.renewals_most_seasons:
            raise field_error("Choose the season whose spots can be renewed", "renewals_from_id")
        return None
    last = queries.period_row(conn, body.renewals_from_id)
    if not last or (current and last["id"] == current["id"]) or last["starts_at"] >= starts:
        raise field_error("Choose a season that starts before this one", "renewals_from_id")
    until = read_moment(body.renewals_until, tz, "The last day to renew", "renewals_until")
    if not opens < until <= ends:
        raise field_error("The last day to renew must be after sales open and before the season ends", "renewals_until", "sales_open_at")
    return until


def _write(conn: Conn, body: PeriodIn, current: Row | None) -> int:
    """Add a period, or replace ``current``. Returns its id."""
    tz = city_timezone(conn)
    opens = read_moment(body.sales_open_at, tz, "Sales open", "sales_open_at")
    starts = read_moment(body.starts_at, tz, "Start", "starts_at")
    ends = read_moment(body.ends_at, tz, "End", "ends_at")
    closes = read_moment(body.sales_close_at, tz, "Sales close", "sales_close_at") if body.sales_close_at.strip() else None
    if ends <= starts:
        raise field_error("The end must be after the start", "ends_at", "starts_at")
    if opens >= ends:
        raise field_error("Sales must open before the period ends", "sales_open_at", "ends_at")
    if closes and closes <= opens:
        raise field_error("Sales must close after they open", "sales_close_at", "sales_open_at")
    if body.household_limit and not body.residents_only:
        raise field_error("A limit for each household needs a sale for residents only", "household_limit", "residents_only")
    newly_limited = body.residents_only and not (current and current["residents_only"])
    if newly_limited and not residency.load_settings(conn)["enabled"]:
        raise field_error("Turn on address verification first, under Resident Addresses. Otherwise nobody could buy.", "residents_only")
    keys = [f.key for f in body.fields]
    if len(keys) != len(set(keys)):
        raise Refusal("Application field keys must be unique")
    map_ids = sorted(set(body.map_ids))
    if queries.count_maps(conn, map_ids) != len(map_ids):
        raise Refusal("Map not found")
    values = {
        **body.model_dump(exclude={"map_ids"}),
        "name": body.name,
        "sales_open_at": opens,
        "sales_close_at": closes,
        "starts_at": starts,
        "ends_at": ends,
        "fields": Jsonb([f.model_dump() for f in body.fields]),
        "attachment_label": body.attachment_label.strip(),
        "pay_later_instructions": body.pay_later_instructions.strip(),
        "link_name": _link_name(conn, body, current),
        "renewals_until": _renewals_until(conn, body, current, opens, starts, ends, tz),
    }
    if current is None:
        period_id = queries.insert_period(conn, values)
    else:
        period_id = current["id"]
        moved = current["starts_at"] != starts or current["ends_at"] != ends
        if moved and queries.period_has_live_orders(conn, period_id):
            raise Conflict("Dates cannot change once spots are reserved")
        queries.update_period(conn, period_id, values, shown=lambda _: _load(conn, period_id))
    queries.set_period_maps(conn, period_id, map_ids)
    return period_id


def list_periods() -> list[dict]:
    with pool.connection() as conn:
        tz = city_timezone(conn)
        return [period_dict(conn, r, tz) for r in queries.all_periods(conn)]


def create_period(body: PeriodIn, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        result = _load(conn, _write(conn, body, None))
        record_audit(actor, "spot_period.created", "spot_periods", result["id"], body.name, conn=conn)
        return result


def replace_period(period_id: int, body: PeriodIn, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        result = _load(conn, _write(conn, body, get_period(conn, period_id)))
        record_audit(actor, "spot_period.updated", "spot_periods", period_id, body.name, conn=conn)
        return result


def _next_year(value: str) -> str:
    dt = datetime.fromisoformat(value)
    try:
        dt = dt.replace(year=dt.year + 1)
    except ValueError:  # 29 February
        dt = dt.replace(year=dt.year + 1, day=28)
    return dt.strftime("%Y-%m-%dT%H:%M")


def copy_period(period_id: int, actor: str) -> dict:
    """Next year's period: same maps, price and form, every date moved one year on."""
    with pool.connection() as conn, conn.transaction():
        src = _load(conn, period_id)
        old_year = src["starts_at"][:4]
        name = src["name"]
        src["name"] = name.replace(old_year, str(int(old_year) + 1)) if old_year in name else f"{name} (copy)"
        for key in ("sales_open_at", "sales_close_at", "starts_at", "ends_at", "renewals_until"):
            if src[key]:
                src[key] = _next_year(src[key])
        src["is_active"] = False
        if src["renewals_from_id"] is not None:
            src["renewals_from_id"] = period_id  # those who have the spots now
        body = PeriodIn.model_validate({k: src[k] for k in PeriodIn.model_fields})
        result = _load(conn, _write(conn, body, None))
        record_audit(actor, "spot_period.copied", "spot_periods", result["id"], result["name"], conn=conn)
        return result


def delete_period(period_id: int, actor: str) -> str:
    """Delete a period nobody has reserved in. Returns its name."""
    with pool.connection() as conn, conn.transaction():
        name = get_period(conn, period_id)["name"]
        expire_holds(conn)
        files = queries.delete_abandoned_orders(conn, period_id)
        if queries.period_has_orders(conn, period_id):
            raise Conflict("This period has reservations. Turn it off instead.")
        ask_to_delete(f'"{name}"')
        queries.delete_period(conn, period_id)
        record_audit(actor, "spot_period.deleted", "spot_periods", period_id, name, conn=conn)
    remove_unused_files(files)
    return name
