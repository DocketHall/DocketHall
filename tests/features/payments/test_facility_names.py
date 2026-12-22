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
"""Two reservable facilities cannot share a name."""

from tests.support.payments import ok

FACILITIES = "/api/calendar/facilities"


def test_a_facility_name_already_in_use_is_reported(admin_client):
    ok(admin_client.post(FACILITIES, json={"name": "North Pavilion"}), 201)
    other = ok(admin_client.post(FACILITIES, json={"name": "South Pavilion"}), 201)
    created = admin_client.post(FACILITIES, json={"name": "North Pavilion"})
    assert created.status_code == 409 and "already exists" in created.json()["detail"]
    renamed = admin_client.patch(f"{FACILITIES}/{other['id']}", json={"name": "North Pavilion", "capacity": "5"})
    assert renamed.status_code == 409 and "already exists" in renamed.json()["detail"]
    names = {f["id"]: f["name"] for f in ok(admin_client.get(FACILITIES))}
    assert names[other["id"]] == "South Pavilion"
