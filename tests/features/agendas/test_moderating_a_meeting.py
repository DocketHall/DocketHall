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
"""Staff remove what residents sent in for a meeting: comments, speaker requests and caption files."""

import pytest

from tests.support.agendas import COMING, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.fixture()
def agenda(admin_client):
    made = make_agenda(admin_client, "Item", meeting_date=COMING)
    finalize(admin_client, made["id"])
    return made["id"]


def _comment(client, agenda, body="Please fix the road."):
    ok(client.post(f"/api/agendas/public/{agenda}/comments", json={"body": body}), 201)
    return sql("SELECT max(id) FROM agenda_public_comments")[0]


def test_a_comment_is_public_only_while_staff_allow_it(admin_client, anon_client, applicant_client, agenda):
    comment = _comment(applicant_client, agenda)
    url = f"/api/agendas/{agenda}/comments/{comment}"

    def public():
        return "Please fix the road." in anon_client.get(f"/api/agendas/public/{agenda}").text

    shown = {}
    for status in ("approved", "hidden", "approved"):
        assert ok(admin_client.patch(url, json={"status": status})) == {"id": comment, "status": status}
        shown[status] = public()
    assert shown == {"approved": True, "hidden": False}
    assert admin_client.patch(url, json={"status": "anything"}).status_code == 422


def test_a_deleted_comment_is_gone_and_the_others_stay(admin_client, applicant_client, agenda):
    first, second = _comment(applicant_client, agenda), _comment(applicant_client, agenda, "Keep the park open.")
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda}/comments/{first}"))
    assert [c["id"] for c in ok(admin_client.get(f"/api/agendas/{agenda}/comments"))] == [second]
    assert admin_client.delete(f"/api/agendas/{agenda}/comments/{first}").status_code == 404


def test_a_speaker_can_be_removed(admin_client, agenda):
    url = f"/api/agendas/{agenda}/speakers"
    first, second = (ok(admin_client.post(url, json={"speaker_name": name}), 201)["id"] for name in ("Pat", "Sam"))
    assert ok(agree(admin_client, "DELETE", f"{url}/{first}")) == {"deleted": True, "id": first}
    assert [s["id"] for s in ok(admin_client.get(url))] == [second]


def test_comments_and_speakers_are_reached_only_through_their_own_meeting(admin_client, applicant_client, agenda):
    comment = _comment(applicant_client, agenda)
    speaker = ok(admin_client.post(f"/api/agendas/{agenda}/speakers", json={"speaker_name": "Pat"}), 201)["id"]
    other = make_agenda(admin_client)["id"]
    assert admin_client.patch(f"/api/agendas/{other}/comments/{comment}", json={"status": "hidden"}).status_code == 404
    assert admin_client.delete(f"/api/agendas/{other}/comments/{comment}").status_code == 404
    assert admin_client.delete(f"/api/agendas/{other}/speakers/{speaker}").status_code == 404
    assert sql("SELECT (SELECT count(*) FROM agenda_public_comments), (SELECT count(*) FROM agenda_speakers)") == (1, 1)


def test_removed_captions_are_no_longer_offered(admin_client, anon_client, agenda):
    patch_agenda(admin_client, agenda, media_url="https://example.com/meeting.mp4", media_type="video", media_captions_confirmed=True)
    captions = b"WEBVTT\n\n00:00.000 --> 00:02.000\nGood evening\n"
    ok(admin_client.post(f"/api/agendas/{agenda}/captions", files={"file": ("meeting.vtt", captions, "text/vtt")}))
    public = f"/api/agendas/public/{agenda}/captions.vtt"
    assert "Good evening" in anon_client.get(public).text
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda}/captions"))
    assert anon_client.get(public).status_code == 404
    assert get_agenda(admin_client, agenda)["id"] == agenda
