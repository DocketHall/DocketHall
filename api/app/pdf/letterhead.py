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

"""The city's name and contact details, for the top of a letter or certificate."""
from __future__ import annotations

from ..db.rows import Conn
from ..site_settings.queries import load_city_title_or_name, load_site_settings
from .ua import esc


def letterhead_html(conn: Conn) -> str:
    """The sender's details, or nothing for a city that has not entered any."""
    settings = load_site_settings(conn)
    name = load_city_title_or_name(conn)
    contact = " · ".join(
        esc(line)
        for value in (settings.get("office_address"), settings.get("office_phone"))
        for line in str(value or "").splitlines()
        if line.strip()
    )
    parts = [f"<strong>{esc(name)}</strong>" if name else "", contact]
    text = "<br/>".join(part for part in parts if part)
    return f'<p class="letterhead">{text}</p>' if text else ""
