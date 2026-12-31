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

"""Which names a page under /reserve may have. Each module makes the addresses of its own pages."""
from __future__ import annotations

import re

LINK_NAME_MAX = 80
_LINK_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# /reserve/facility-3-... and /reserve/program-7-... are taken by those two kinds.
_RESERVED = re.compile(r"(facility|program)(-[0-9]+(-|$)|$)")


def is_link_name(value: str) -> bool:
    return len(value) <= LINK_NAME_MAX and bool(_LINK_NAME.fullmatch(value)) and not _RESERVED.match(value)
