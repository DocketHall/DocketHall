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
"""The answer for the public City Code page, made once after each change and kept in memory for each city."""
from __future__ import annotations

import threading

from ...db import pool
from ...tenancy import get_current_tenant_slug
from . import queries
from .models import CodeOut
from .tree import load_tree

_MOST_KEPT_BYTES = 64 * 1024 * 1024  # for all cities together
_kept: dict[str, tuple[str, bytes]] = {}
_lock = threading.Lock()


def public_code_json() -> bytes:
    """Every published chapter and section, as JSON. A change in the editor shows in the next answer."""
    city = get_current_tenant_slug() or "default"
    with pool.connection() as conn:
        # Read before the text: if the code changes in between, the next request makes a new copy.
        version = queries.code_version(conn)
        kept = _kept.get(city)
        if kept and kept[0] == version:
            return kept[1]
        chapters = load_tree(conn, published_only=True)
    answer = CodeOut.model_validate({"chapters": chapters}).model_dump_json(exclude_unset=True).encode("utf-8")
    with _lock:
        _kept.pop(city, None)
        _kept[city] = (version, answer)
        while sum(len(made) for _, made in _kept.values()) > _MOST_KEPT_BYTES:
            del _kept[next(iter(_kept))]
    return answer
