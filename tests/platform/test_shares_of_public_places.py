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

"""One connection cannot use up every place for comments on an agenda or responses to a posting."""

import string

from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.payments import ok, sql, uid


def test_comments_from_one_connection_leave_room_for_others(admin_client, applicant_client, monkeypatch):
    from app.modules.agendas import comments

    monkeypatch.setattr(comments, "_MAX_PUBLIC_COMMENTS_PER_CLIENT_PER_AGENDA", 2)
    monkeypatch.setattr(comments, "get_client_ip", lambda request: "198.51.100.7")
    first, second = (finalize(admin_client, make_agenda(admin_client, meeting_date=COMING)["id"])["id"] for _ in range(2))

    def comment(agenda, client=applicant_client):
        return client.post(f"/api/agendas/public/{agenda}/comments", json={"body": "Please fix the road."})

    sent = ok(comment(first), 201)["id"]
    ok(comment(first, admin_client), 201)  # Another account at the same address.
    refused = comment(first)
    assert (refused.status_code, "from this connection" in refused.json()["detail"]) == (429, True)
    ok(comment(second), 201)
    ok(admin_client.patch(f"/api/agendas/{first}/comments/{sent}", json={"status": "hidden"}))
    ok(comment(first), 201)
    monkeypatch.setattr(comments, "get_client_ip", lambda request: "198.51.100.8")
    ok(comment(first), 201)
    assert sql("SELECT count(*) FROM agenda_public_comments WHERE client_key = '' OR client_key LIKE '%%198.51%%'") == (0,)


def test_responses_from_one_connection_leave_room_for_others(anon_client, admin_client, monkeypatch):
    from app.modules.communications.notices import responses

    monkeypatch.setattr(responses, "_MAX_RESPONSES_PER_CLIENT", 2)
    monkeypatch.setattr(responses, "get_client_ip", lambda request: "198.51.100.7")
    first, second = (sql("INSERT INTO city_notices (title, category) VALUES ('Clerk', 'job') RETURNING id")[0] for _ in range(2))

    def respond(notice):
        return anon_client.post(f"/api/notices/public/{notice}/respond", json={
            "applicant_name": "Sam Roe", "applicant_phone": "555-010-0100", "cover_note": uid()})

    assert [respond(first).status_code for _ in range(3)] == [201, 201, 429]
    ok(respond(second), 201)
    monkeypatch.setattr(responses, "get_client_ip", lambda request: "198.51.100.8")
    ok(respond(first), 201)
    listed = ok(admin_client.get(f"/api/notices/{first}/responses"))["items"]
    assert len(listed) == 3 and "client_key" not in listed[0]


def test_a_full_posting_still_takes_a_few_responses_from_each_connection(anon_client, monkeypatch):
    from app.modules.communications.notices import responses

    monkeypatch.setattr(responses, "_MAX_RESPONSES_PER_NOTICE", 3)
    monkeypatch.setattr(responses, "_MAX_RESPONSES_PER_CLIENT_WHEN_FULL", 2)
    notice = sql("INSERT INTO city_notices (title, category) VALUES ('Clerk', 'job') RETURNING id")[0]

    def respond(address):
        monkeypatch.setattr(responses, "get_client_ip", lambda request: address)
        return anon_client.post(f"/api/notices/public/{notice}/respond", json={
            "applicant_name": "Sam Roe", "applicant_phone": "555-010-0100", "cover_note": uid()}).status_code

    assert [respond("198.51.100.7") for _ in range(4)] == [201, 201, 201, 409]
    assert [respond("198.51.100.8") for _ in range(3)] == [201, 201, 409]


def test_a_full_speaker_list_still_takes_a_few_from_each_connection(admin_client, anon_client, monkeypatch):
    from app.modules.agendas import live_meeting

    monkeypatch.setattr(live_meeting, "MAX_PUBLIC_SPEAKERS_PER_AGENDA", 3)
    monkeypatch.setattr(live_meeting, "MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL", 2)
    agenda = finalize(admin_client, make_agenda(admin_client, meeting_date=COMING)["id"])["id"]

    people = iter(string.ascii_uppercase)  # one person signs up only once

    def sign_up(address):
        monkeypatch.setattr(live_meeting, "get_client_ip", lambda request: address)
        return anon_client.post(f"/api/agendas/public/{agenda}/speakers", json={
            "speaker_name": f"Pat {next(people)} Doe", "phone": "555-0100", "stance": "neutral"}).status_code

    assert [sign_up("198.51.100.7") for _ in range(4)] == [201, 201, 201, 429]
    assert [sign_up("198.51.100.8") for _ in range(3)] == [201, 201, 429]
