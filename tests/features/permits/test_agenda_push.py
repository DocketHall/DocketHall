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


import pytest

from tests.support.modules import leave_out, switch_off
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import sign_up


def push(client, permit):
    return client.post(f"/api/permits/{permit['id']}/push-to-agenda")


@pytest.mark.parametrize(("take_away", "permissions", "status"), [
    (None, ["agendas.manage"], 200), (None, [], 403), (switch_off, ["agendas.manage"], 404), (leave_out, ["agendas.manage"], 404),
])
def test_a_permit_goes_to_the_agenda_only_with_agenda_access(
    admin_client, applicant_client, api_app, monkeypatch, take_away, permissions, status
):
    permit = make_permit(admin_client, applicant_client)
    planner = sign_up(api_app, "non_admin_staff", "permits.manage", *permissions)
    if take_away:
        take_away(monkeypatch, "agendas")
    before = sql("SELECT count(*) FROM agenda_items")[0]
    answer = push(planner, permit)
    ok(answer, status)
    assert status != 403 or answer.json()["detail"].count("Manage Agendas, Backlog & Agenda Preferences") == 1
    assert sql("SELECT count(*) FROM agenda_items")[0] - before == int(status == 200)
