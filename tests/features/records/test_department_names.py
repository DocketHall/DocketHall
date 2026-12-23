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

"""The performance page names a department only when the city's own directory does."""

import pytest

from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql


@pytest.mark.parametrize(("take_away", "names"), [(switch_off, {"Parks", "City Clerk"}), (leave_out, {"Other", "City Clerk"})])
def test_departments_while_the_directory_is_off_or_gone(anon_client, monkeypatch, take_away, names):
    sql("INSERT INTO city_directory_entries (name, department, is_public) VALUES ('Lee', 'Parks', TRUE)")
    for department in ("PARKS", "city clerk"):
        ok(anon_client.post("/api/records/requests/public", json={
            "requester_name": "Pat", "subject": "Budget", "department": department}), 201)
    take_away(monkeypatch, "communications")
    found = ok(anon_client.get("/api/public/performance"))["foia_by_department"]
    assert {r["department"] for r in found} == names
