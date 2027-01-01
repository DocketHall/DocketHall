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

"""The SQL behind the settings of single sign-on. The accounts are in auth/user_queries.py."""
from __future__ import annotations

from ..db.rows import Conn, Row


def saved_settings(conn: Conn, provider: str) -> Row | None:
    """The settings of a sign-in service. Its secret is still encrypted."""
    return conn.execute(
        "SELECT enabled, api_key, project_id, config FROM core_integrations WHERE provider = %s",
        (provider,),
    ).fetchone()
