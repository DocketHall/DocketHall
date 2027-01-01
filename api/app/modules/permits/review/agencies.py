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

"""The approvals of other agencies that a permit waits for, such as a watershed district or the state."""
from datetime import date

from ....db.rows import Row
from ....values.dates import require_order
from ....values.field_errors import field_error
from ..values import AgencyApprovalState

AGENCY_LENGTH = 200


def approval_state(row: Row | dict, today: date) -> AgencyApprovalState:
    """Where this approval stands. One is good through the day it expires."""
    if not row["received_on"]:
        return "awaited" if row["is_required"] else "not_required"
    return "expired" if row["expires_on"] and row["expires_on"] < today else "received"


def outstanding(approvals: list[dict]) -> list[str]:
    """The agencies whose approval the permit needs and does not have, and which of them gave one that has expired."""
    return [
        f"{a['agency']} (expired)" if a["state"] == "expired" else a["agency"]
        for a in approvals if a["is_required"] and a["state"] != "received"
    ]


def check_days(sent: dict, stored: Row | dict, today: date) -> None:
    """Refuse days that cannot be. Only what was sent is checked, so that an older entry does not stop another change."""
    received, expires = sent.get("received_on"), sent.get("expires_on")
    if received and received > today:
        raise field_error("The day it was received cannot be in the future", "received_on")
    if received or expires:
        require_order(
            sent.get("received_on", stored["received_on"]), sent.get("expires_on", stored["expires_on"]),
            "The approval cannot expire before it was received", "expires_on",
        )


def clean_agency_names(names: list[str]) -> list[str]:
    """The names a city offers to choose from: each once, whatever the capitals."""
    kept: dict[str, str] = {}
    for name in filter(None, map(str.strip, names)):
        kept.setdefault(name.lower(), name)
    return list(kept.values())
