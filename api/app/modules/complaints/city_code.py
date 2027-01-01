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

"""The sections of the City Code that cases point to. Everything complaints read of the code is asked for here.

Cases keep their sections while the City Code is off, so it is asked even then.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable

from ...registry.offers import CodeCitations
from ...registry import find_offer
from ...db.rows import Conn

logger = logging.getLogger(__name__)


def section_exists(conn: Conn, section_id: int) -> bool:
    code = find_offer(CodeCitations, even_if_off=True)
    return code is not None and section_id in code.sections(conn, [section_id])


def linked_sections(conn: Conn, section_ids: Iterable[int | None]) -> dict[int, dict]:
    """What a case shows of each section, by ID. A case can be read without them, so a failure leaves them out."""
    wanted = sorted({number for number in section_ids if number})
    code = find_offer(CodeCitations, even_if_off=True)
    if not wanted or not code:
        return {}
    try:
        with conn.transaction():
            found = code.sections(conn, wanted)
    except Exception:
        logger.warning("Could not load code sections", exc_info=True)
        return {}
    return {number: section._asdict() for number, section in found.items()}


def linked_section(conn: Conn, section_id: int | None) -> dict | None:
    return linked_sections(conn, [section_id]).get(section_id or 0)


def published_sections(conn: Conn) -> list[tuple[str, str]]:
    """The number and title of each section the public may see."""
    code = find_offer(CodeCitations, even_if_off=True)
    return code.published(conn) if code else []
