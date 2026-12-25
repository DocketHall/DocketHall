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

"""The clerk can reach everyone who signs up to speak online."""
import pytest

from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.payments import ok


@pytest.fixture
def agenda(admin_client):
    return finalize(admin_client, make_agenda(admin_client, meeting_date=COMING)["id"])["id"]


def _blamed(res):
    assert res.status_code in (400, 422), res.text
    return [d["loc"][-1] for d in res.json()["detail"]]


@pytest.mark.parametrize("place", ["public/", ""], ids=["resident", "clerk"])
def test_a_phone_number_that_cannot_be_dialed_is_refused(admin_client, agenda, place):
    res = admin_client.post(f"/api/agendas/{place}{agenda}/speakers", json={"speaker_name": "Ann Lee", "phone": "call me"})
    assert _blamed(res) == ["phone"]


@pytest.mark.parametrize("contact", [{"phone": "555-0100"}, {"email": "ann@example.org"}])
def test_an_email_or_a_phone_number_is_enough(anon_client, agenda, contact):
    ok(anon_client.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": "Ann Lee", **contact}), 201)


def test_a_resident_who_leaves_neither_is_refused(anon_client, agenda):
    res = anon_client.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": "Ann Lee", "email": " ", "phone": " "})
    assert _blamed(res) == ["email", "phone"]


def test_the_clerk_can_add_somebody_in_the_room_by_name_alone(admin_client, agenda):
    ok(admin_client.post(f"/api/agendas/{agenda}/speakers", json={"speaker_name": "Ann Lee"}), 201)
