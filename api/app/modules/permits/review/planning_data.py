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

"""What staff write down about the planning side of a permit: its dates, conditions and neighbors."""
import re
from typing import Any

from fastapi import HTTPException

from ....values.dates import date_text
from ....values.field_errors import field_error
from ..catalog.decision_deadline import read_days

_PLANNING_TEXT_KEYS = (
    "complete_date", "extension_notice_date", "zoning_district",
    "planning_commission_date", "public_hearing_date",
    "neighbor_notice_sent_date", "council_hearing_date", "conditions_of_approval",
    "hearing_time", "hearing_place", "hearing_comments_to",
)
_PLANNING_TEXT_LIMITS = {"conditions_of_approval": 10000, "hearing_place": 500, "hearing_comments_to": 500}


def _planning_text(raw: dict[str, Any], key: str) -> str:
    """One text value of the planning data, cut to length. A date or a time must be written as one."""
    v = str(raw.get(key) or "").strip()[:_PLANNING_TEXT_LIMITS.get(key, 200)]
    if key.endswith("_date") and v:
        return date_text(v, f"{key.replace('_', ' ').title()} must be YYYY-MM-DD", field=key)
    if key == "hearing_time" and v and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise field_error("Hearing Time must be a time such as 18:30, on a 24-hour clock", key)
    return v


def _abutting_owners(owners: Any) -> list[dict[str, str]]:
    if not isinstance(owners, list):
        return []
    if len(owners) > 500:
        raise HTTPException(status_code=400, detail="Abutting owners list exceeds maximum of 500 entries")
    abut = []
    for entry in owners[:500]:
        if not isinstance(entry, dict):
            continue
        nm = str(entry.get("name") or "").strip()[:200]
        ad = str(entry.get("address") or "").strip()[:200]
        pid = str(entry.get("parcel_id") or "").strip()[:200]
        if nm or ad:
            abut.append({"name": nm, "address": ad, "parcel_id": pid})
    return abut


def clean_planning_data(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {k: _planning_text(raw, k) for k in _PLANNING_TEXT_KEYS}
    # The name is from when every extension was 60 days: it says that an extension notice was sent.
    out["extended_60_days"] = bool(raw.get("extended_60_days"))
    # A permit's own numbers of days; blank is those of its type, and 0 is no deadline.
    out["decision_days"] = read_days(raw.get("decision_days"), "decision_days", least=0)
    out["decision_days_extended"] = read_days(raw.get("decision_days_extended"), "decision_days_extended")
    if raw.get("agenda_backlog_id"):
        out["agenda_backlog_id"] = int(raw["agenda_backlog_id"])
    out["abutting_owners"] = _abutting_owners(raw.get("abutting_owners"))
    return out
