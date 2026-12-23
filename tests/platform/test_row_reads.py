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

"""The check that app code reads columns by name, which runs around every test (see ``tests/conftest.py``)."""

import pytest

from tests.support.row_reads import APP, by_position


@pytest.mark.parametrize(("query", "read", "noticed"), [
    ("SELECT 1 AS id, 2 AS amount", lambda row: row[1], True),
    ("SELECT 1 AS id, 2 AS amount", lambda row: row["amount"], False),
    ("SELECT count(*) FROM users", lambda row: row[0], False),
])
def test_only_a_position_in_a_row_of_several_columns_is_noticed(api_client, query, read, noticed):
    from app.db import pool

    with pool.connection() as conn:
        row = conn.execute(query).fetchone()
    read.__code__ = read.__code__.replace(co_filename=f"{APP}/example.py")  # As if a file of the app read it.
    read(row)
    found = by_position.copy()
    by_position.clear()
    assert bool(found) is noticed
