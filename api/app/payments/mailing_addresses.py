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

"""Late fees, delinquency notices and their daily job."""
"""Where a bill is mailed. The letter and the printed statement both read it here, so they show the same address."""

import re
from collections.abc import Mapping

_CITY_STATE_ZIP = re.compile(r"^(.+?),\s*([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)$")
# A line that ends in a state and ZIP is the city line, with or without its comma.
_CITY_LINE = re.compile(r"\b[A-Za-z]{2}\s+\d{5}(?:-\d{4})?$")


def split_city_line(line: str) -> tuple[str, str, str]:
    """The city, state and ZIP of a line such as "Oakdale, MN 55000", or three blanks."""
    found = _CITY_STATE_ZIP.match(line.strip())
    return (found[1].strip(), found[2].upper(), found[3]) if found else ("", "", "")


def unit_line(line2: str) -> str:
    """The second address line, or "" when it only repeats the city."""
    return "" if _CITY_LINE.search(line2.strip()) else line2.strip()


def postal_lines(address: Mapping) -> list[str]:
    """The address under the name on a printed statement."""
    line1, line2, city, state, zip_code = (
        str(address.get(f"mailing_{part}") or "").strip() for part in ("address_line1", "address_line2", "city", "state", "zip")
    )
    lines = [line1, unit_line(line2), f"{city}, {state} {zip_code}"] if city and state and zip_code else [line1, line2]
    return [line for line in lines if line]
