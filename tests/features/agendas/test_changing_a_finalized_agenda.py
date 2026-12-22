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

"""Editing and approval."""
"""What staff are told, and what stays confirmed, once an agenda is final."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda


def test_every_refused_change_says_the_agenda_is_finalized(admin_client):
    agenda = make_agenda(admin_client)
    url = f"/api/agendas/{agenda['id']}/items"
    item = admin_client.post(url, json={"title": "Paving"}).json()["items"][0]["id"]
    finalize(admin_client, agenda["id"])
    for res in (admin_client.post(url, json={"title": "Late"}), admin_client.delete(f"{url}/{item}")):
        assert res.status_code == 400
        assert res.json()["detail"] == "This agenda is finalized and cannot be changed. An administrator can reopen it."
    assert [i["id"] for i in get_agenda(admin_client, agenda["id"])["items"]] == [item]


@pytest.mark.parametrize("final", [False, True])
def test_removing_captions_asks_for_a_new_check_until_the_agenda_is_final(admin_client, final):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda, media_url="https://example.org/june.mp4", media_type="video")
    url = f"/api/agendas/{agenda}/captions"
    captions = b"WEBVTT\n\n00:00.000 --> 00:02.000\nGood evening\n"
    assert admin_client.post(url, files={"file": ("june.vtt", captions, "text/vtt")}).status_code == 200
    patch_agenda(admin_client, agenda, media_captions_confirmed=True)
    if final:
        finalize(admin_client, agenda)
    after = admin_client.delete(url).json()
    assert (after["media_captions_name"], after["media_captions_confirmed"]) == ("", final)
