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

"""Ask one module for its part of a shared page, so that a fault in it does not take the page down."""

from collections.abc import Callable
from contextlib import nullcontext
import logging

from ..monitoring import observability
from ..values.field_errors import is_unstorable_text
from ..db.rows import Conn

logger = logging.getLogger(__name__)


def answer_of[T, D](
    conn: Conn | None, module_id: str, part: str, supply: Callable[[], T], otherwise: D, failed: list[str] | None = None
) -> T | D:
    """What ``supply`` returns, or ``otherwise`` if it fails. The fault is logged and sent as an error alert.

    A failed query is undone, so the modules after this one can still use ``conn``. The module's id is added
    to ``failed``, for pages that say what is missing.
    """
    try:
        with conn.transaction() if conn else nullcontext():
            return supply()
    except Exception as exc:
        # The database is gone, or the visitor sent text it cannot hold: not the module's fault.
        if (conn and conn.closed) or is_unstorable_text(exc):
            raise
        logger.exception("The %s module could not supply its %s", module_id, part)
        observability.send_error_alert(type(exc).__name__, f"{part} of the {module_id} module")
        if failed is not None and module_id not in failed:
            failed.append(module_id)
        return otherwise
