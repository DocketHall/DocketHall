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

"""Forms and pages with the same title each get their own address, even when they are saved at the same moment."""

import pytest

from tests.support.integrations import during
from tests.support.payments import ok
from tests.support.questions import agree


@pytest.mark.parametrize(("path", "table"), [("/api/forms", "city_forms"), ("/api/pages", "city_pages")])
def test_an_address_someone_else_just_took_is_not_reused(admin_client, path, table):
    take = f"INSERT INTO {table} (slug, title) VALUES ('summer-hours', 'Summer Hours')"
    [res] = during(take, (), lambda: agree(admin_client, "POST", path, json={"title": "Summer Hours", "body": "Text", "fields": [{"label": "Note"}]}))
    assert ok(res, 201)["slug"].startswith("summer-hours-")
