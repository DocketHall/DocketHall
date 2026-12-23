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


"""The arguments of a proposed action, as the person confirming reads them."""

from __future__ import annotations

import json


def action_value_text(value: object) -> str:
    """One argument as shown to the person confirming. It is never shortened."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def describe_action_values(args: dict) -> str:
    """List every argument of a proposed action, so the person confirming sees what will be written."""
    parts: list[str] = []
    for key, value in (args or {}).items():
        if value is None or value == "" or value == []:
            continue
        parts.append(f"{key.replace('_', ' ')}: {' '.join(action_value_text(value).split())}")
    return "; ".join(parts)
