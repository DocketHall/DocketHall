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

"""How the city's papers and emails name City Hall."""

from ..db.rows import Conn
from .queries import load_site_settings


def city_hall(conn: Conn) -> str:
    """City Hall, with its address and phone number when the city has entered them."""
    settings = load_site_settings(conn)
    details = ", ".join(
        " ".join(str(value).split()) for value in (settings.get("office_address"), settings.get("office_phone")) if value
    )
    return f"City Hall ({details})" if details else "City Hall"


def pay_at_city_hall(conn: Conn, number: str) -> str:
    """The way to pay that every city has. ``number`` says what to quote, such as "reservation number RES-1"."""
    return f"In person or by mail: contact {city_hall(conn)} and give {number}."
