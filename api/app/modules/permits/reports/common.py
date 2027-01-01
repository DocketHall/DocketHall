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

"""What the permit reports share: the city's title and how dates are read and printed."""
import logging
from datetime import date
from typing import Any

from ....db.rows import Conn
from ....site_settings.queries import load_city_title

logger = logging.getLogger(__name__)

BAD_DATE = "Invalid date '{value}' (expected YYYY-MM-DD)"


def get_city_title(conn: Conn) -> str:
    try:
        with conn.transaction():
            return load_city_title(conn) or "DocketHall"
    except Exception:
        logger.debug("Using default city_title for report", exc_info=True)
    return "DocketHall"


def fmt_mdy(val: Any) -> str:
    if val is None:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%m/%d/%Y")
    s = str(val).strip()
    if len(s) >= 10:
        try:
            return date.fromisoformat(s[:10]).strftime("%m/%d/%Y")
        except ValueError:
            return s
    return s
