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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Permit types and uses have unique names."""

import pytest

from tests.support.payments import ok

TAKEN = "already exists"


@pytest.mark.parametrize("kind", ["types", "uses"])
def test_a_name_that_is_taken_is_refused(admin_client, kind):
    url, more = f"/api/permits/admin/{kind}", {}
    if kind == "uses":
        more = {"permit_type_id": ok(admin_client.post("/api/permits/admin/types", json={"name": "Sheds"}), 201)["id"]}
    ok(admin_client.post(url, json={"name": "Garden", **more}), 201)
    other = ok(admin_client.post(url, json={"name": "Garage", **more}), 201)["id"]
    for res in (admin_client.post(url, json={"name": "Garden", **more}), admin_client.patch(f"{url}/{other}", json={"name": "Garden"})):
        assert res.status_code == 409, res.text
        assert TAKEN in res.json()["detail"]
    ok(admin_client.patch(f"{url}/{other}", json={"name": "Garage"}))


def test_a_use_needs_a_permit_type_that_exists(admin_client):
    url = "/api/permits/admin/uses"
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Yard Work"}), 201)["id"]
    use = ok(admin_client.post(url, json={"name": "Garden", "permit_type_id": kind}), 201)["id"]
    for res in (admin_client.post(url, json={"name": "Garage", "permit_type_id": 999999}),
                admin_client.patch(f"{url}/{use}", json={"permit_type_id": 999999})):
        assert res.status_code == 404, res.text
