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

"""What the public sees of a resident who signs up to speak."""

import pytest

from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.payments import ok, sql


@pytest.fixture()
def agenda(admin_client):
    return finalize(admin_client, make_agenda(admin_client, "Budget", meeting_date=COMING)["id"])["id"]


def _sign_up(client, agenda, name="Pat Doe", **fields):
    return client.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": name, "phone": "555-0100", **fields})


@pytest.mark.parametrize("name", ["Mayor Smith", "City Council", "Jo Rivera", "pat@example.com", "Visit example.com/x", "P\u0430t Smith"])
def test_nobody_signs_up_as_an_official_or_with_something_that_is_no_name(anon_client, agenda, name):
    sql("UPDATE users SET first_name = 'Jo', last_name = 'Rivera' WHERE username = 'admin'")
    assert _sign_up(anon_client, agenda, name).status_code == 400
    assert sql("SELECT count(*) FROM agenda_speakers") == (0,)


def test_officials_sign_up_under_their_own_name(admin_client, agenda):
    sql("UPDATE users SET first_name = 'Jo', last_name = 'Rivera' WHERE username = 'admin'")
    assert ok(_sign_up(admin_client, agenda, "Jo Rivera"), 201)["speaker_name"] == "Jo Rivera"


def test_the_organization_is_public_once_the_clerk_calls_the_speaker(admin_client, anon_client, agenda):
    typed = {"organization": "Buy at Joe's", "topic_note": "Call 555-0100"}
    speaker = ok(_sign_up(anon_client, agenda, **typed), 201)
    public, board = f"/api/agendas/public/{agenda}/speakers", f"/api/agendas/public/{agenda}/live-board"
    for shown in (speaker, ok(anon_client.get(public))[0], ok(anon_client.get(board))["waiting_speakers"][0]):
        assert (shown["speaker_name"], shown["organization"]) == ("Pat Doe", "")
        assert "topic_note" not in shown
    staff_url = f"/api/agendas/{agenda}/speakers"
    (seen,) = ok(admin_client.get(staff_url))
    assert {name: seen[name] for name in typed} == typed

    ok(admin_client.patch(f"{staff_url}/{speaker['id']}", json={"status": "speaking"}))
    assert ok(anon_client.get(board))["active_speaker"]["organization"] == "Buy at Joe's"
    assert "555-0100" not in anon_client.get(public).text


def test_the_organization_of_a_speaker_the_clerk_adds_is_public(admin_client, anon_client, agenda):
    ok(admin_client.post(f"/api/agendas/{agenda}/speakers", json={"speaker_name": "Sam\nRoe", "organization": "Elm Street"}), 201)
    (shown,) = ok(anon_client.get(f"/api/agendas/public/{agenda}/speakers"))
    assert (shown["speaker_name"], shown["organization"]) == ("Sam Roe", "Elm Street")


def test_a_name_on_two_lines_is_put_on_one(anon_client, agenda):
    assert ok(_sign_up(anon_client, agenda, "Pat\r\n Doe"), 201)["speaker_name"] == "Pat Doe"


def test_the_place_a_speaker_is_told_is_the_one_in_the_list(admin_client, anon_client, agenda):
    public, staff = f"/api/agendas/public/{agenda}/speakers", f"/api/agendas/{agenda}/speakers"

    def places(client=anon_client, url=public):
        return [(s["speaker_name"], s["queue_place"]) for s in ok(client.get(url))]

    def set_status(speaker, status):
        return ok(admin_client.patch(f"{staff}/{speaker['id']}", json={"status": status}))

    ada, bea, cal = (ok(_sign_up(anon_client, agenda, name), 201) for name in ("Ada Poe", "Bea Poe", "Cal Poe"))
    assert [s["queue_place"] for s in (ada, bea, cal)] == [1, 2, 3]
    assert places() == [("Ada Poe", 1), ("Bea Poe", 2), ("Cal Poe", 3)]

    assert anon_client.post("/api/agendas/public/speaker-signups/cancel", params={"token": ada["cancel_token"]}).status_code == 200
    assert ok(_sign_up(anon_client, agenda, "Dov Poe"), 201)["queue_place"] == 3
    assert places() == [("Bea Poe", 1), ("Cal Poe", 2), ("Dov Poe", 3)]

    assert set_status(cal, "speaking")["queue_place"] == 1  # called out of turn
    assert places() == [("Cal Poe", 1), ("Bea Poe", 2), ("Dov Poe", 3)]
    assert set_status(cal, "completed")["queue_place"] is None
    assert ok(admin_client.post(staff, json={"speaker_name": "Eve Poe"}), 201)["queue_place"] == 3
    assert places() == [("Bea Poe", 1), ("Dov Poe", 2), ("Eve Poe", 3), ("Cal Poe", None)]
    assert places(admin_client, staff)[:3] == places()[:3]


def test_a_place_counts_only_this_meeting(admin_client, anon_client, agenda):
    other = finalize(admin_client, make_agenda(admin_client, "Roads", meeting_date=COMING)["id"])["id"]
    ok(_sign_up(anon_client, other), 201)
    assert ok(_sign_up(anon_client, agenda), 201)["queue_place"] == 1
