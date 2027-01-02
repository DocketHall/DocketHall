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

"""Whether a permit needs an as-built drawing: always, or when its project meets one of the criteria that the city set."""
from dataclasses import dataclass

from ....db.rows import Row

CRITERION_LENGTH = 300


@dataclass(frozen=True)
class AsBuiltNeed:
    required: bool
    # Staff have still to say which of the criteria the project meets.
    undecided: bool


def as_built_need(kind: dict, permit: Row | dict) -> AsBuiltNeed:
    """`kind` has the settings of the permit's type; `permit` its status of the drawing and the criteria met."""
    if not kind.get("requires_as_built"):
        return AsBuiltNeed(required=False, undecided=False)
    if not kind["as_built_criteria"]:
        return AsBuiltNeed(required=True, undecided=False)
    met = permit["as_built_criteria_met"]
    if met is not None:
        return AsBuiltNeed(required=bool(met), undecided=False)
    # A drawing that was asked for before the city set criteria is still needed, until staff say otherwise.
    asked = (permit["as_built_status"] or "not_required") != "not_required"
    return AsBuiltNeed(required=asked, undecided=not asked)
