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


"""Suggested access by job."""

from tests.support.complaints import staff
from tests.support.payments import ok

URL = "/api/users/positions"


def positions(admin):
    return {p["key"]: p for p in ok(admin.get(URL))["positions"]}


def test_only_an_administrator_sees_positions(api_app, admin_client):
    assert positions(admin_client)
    assert staff(api_app, "settings.manage", role="admin_staff").get(URL).status_code == 403


def test_every_position_makes_an_account(admin_client):
    for key, position in positions(admin_client).items():
        made = ok(admin_client.post("/api/users", json={
            "username": key, "role": position["role"], "permissions": position["permissions"]}), 201)
        assert made["permissions"] == sorted(position["permissions"]), key


def test_only_positions_that_need_to_may_propose(admin_client):
    may = {key for key, p in positions(admin_client).items() if "agendas.submit" in p["permissions"]}
    assert may == {"department_head", "finance"}


def test_a_module_that_is_off_is_left_out(admin_client):
    assert "utilities.manage" in positions(admin_client)["utility_billing"]["permissions"]
    ok(admin_client.patch("/api/modules/admin/utilities", json={"enabled": False}))
    assert positions(admin_client)["utility_billing"]["permissions"] == []


def test_each_user_type_says_what_it_already_allows(admin_client):
    allowed = ok(admin_client.get(URL))["type_permissions"]
    assert "agendas.submit" in allowed["council_member"]
    assert "agendas.submit" not in allowed["non_admin_staff"]
    assert "agendas.view" in allowed["non_admin_staff"]


def test_public_works_has_work_orders_and_nothing_else_of_311(admin_client):
    assert positions(admin_client)["public_works"]["permissions"] == ["complaints.work_orders"]


def test_no_position_deletes_311_records_or_changes_311_settings(admin_client):
    given = {p for position in positions(admin_client).values() for p in position["permissions"]}
    assert not given & {"complaints.delete", "complaints.settings"}


def test_only_the_code_enforcement_position_sees_who_complained(admin_client):
    may = {key for key, p in positions(admin_client).items() if "complaints.view_private" in p["permissions"]}
    assert may == {"code_enforcement"}
