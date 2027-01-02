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

"""The conditions a permit was approved with, and the documents that must be recorded with the county for it."""
from datetime import date
from textwrap import shorten

from ....db.rows import Row
from ....values.field_errors import field_error
from ..values import ConditionState, HoldStep


def condition_state(row: Row | dict) -> ConditionState:
    """Where this condition stands. One that holds nothing, such as hours of work, goes on for as long as the permit does."""
    if row["met_on"]:
        return "met"
    return "continuing" if row["hold_step"] == "none" else "open"


def _named(condition: dict) -> str:
    text = shorten(condition["description"], 120, placeholder="…").rstrip(".")
    return f"{text} (to be recorded with the county)" if condition["kind"] == "recording" else text


def conditions_before(conditions: list[dict], *steps: HoldStep) -> list[str]:
    """Those that are still to be met before one of these steps."""
    return [_named(c) for c in conditions if c["state"] == "open" and c["hold_step"] in steps]


def check_condition(sent: dict, stored: Row | dict, today: date) -> None:
    """Refuse what cannot be. A recorded document has both its date and its number, or neither yet."""
    if sent.get("met_on") and sent["met_on"] > today:
        raise field_error("The day cannot be in the future", "met_on")
    now = {name: sent.get(name, stored[name]) for name in ("met_on", "document_number")}
    if stored["kind"] == "recording" and bool(now["met_on"]) != bool(now["document_number"]):
        missing = "document_number" if now["met_on"] else "met_on"
        raise field_error("Enter both the day it was recorded and its document number", missing)
