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
"""The recording of a meeting has reviewed captions or a transcript before the public sees it."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.payments import sql

VIDEO, OTHER = "https://example.org/june.mp4", "https://example.org/july.mp4"
CAPTIONS = "Confirm that the video recording has accurate captions"
TRANSCRIPT = "Add a transcript of the audio recording"


def refused(client, agenda_id, reason, **fields):
    before = get_agenda(client, agenda_id)
    res = client.patch(f"/api/agendas/{agenda_id}", json=fields)
    assert res.status_code == 400 and reason in res.text
    assert get_agenda(client, agenda_id) == before


@pytest.mark.parametrize("step", [{"status": "Finalized Agendas"}, {"scheduled_publish_at": "2099-01-01T09:00:00Z"}])
@pytest.mark.parametrize(("recording", "reason", "text"), [
    ({"media_url": VIDEO}, CAPTIONS, {}),
    ({"media_url": VIDEO, "media_type": "audio"}, TRANSCRIPT, {"media_transcript": " Good evening "}),
])
def test_a_recording_is_checked_before_the_agenda_is_published(admin_client, step, recording, reason, text):
    agenda = make_agenda(admin_client)["id"]
    assert patch_agenda(admin_client, agenda, **recording)["media_type"] == recording.get("media_type", "video")
    refused(admin_client, agenda, reason, **step)
    if text:
        refused(admin_client, agenda, reason, media_captions_confirmed=True, **step)
    saved = patch_agenda(admin_client, agenda, media_captions_confirmed=True, **text, **step)
    assert saved["media_transcript"] == text.get("media_transcript", "").strip()


def test_a_recording_is_video_or_audio(admin_client):
    agenda = make_agenda(admin_client)["id"]
    res = admin_client.patch(f"/api/agendas/{agenda}", json={"media_url": VIDEO, "media_type": "podcast"})
    assert (res.status_code, res.json()["detail"][0]["loc"][-1]) == (422, "media_type")
    assert get_agenda(admin_client, agenda)["media_url"] == ""


@pytest.mark.parametrize("public", ["finalized", "scheduled"])
def test_a_public_recording_stays_ready(admin_client, public):
    agenda = make_agenda(admin_client)["id"]
    if public == "finalized":
        finalize(admin_client, agenda)
    else:
        patch_agenda(admin_client, agenda, scheduled_publish_at="2099-01-01T09:00:00Z")
    refused(admin_client, agenda, CAPTIONS, media_url=VIDEO)
    patch_agenda(admin_client, agenda, media_url=VIDEO, media_captions_confirmed=True)
    refused(admin_client, agenda, CAPTIONS, media_url=OTHER)  # The check was of the first recording.
    refused(admin_client, agenda, CAPTIONS, media_captions_confirmed=False)
    refused(admin_client, agenda, TRANSCRIPT, media_type="audio")
    patch_agenda(admin_client, agenda, media_url="")


def test_an_agenda_published_before_the_rule_can_still_be_edited(admin_client):
    agenda = make_agenda(admin_client)["id"]
    finalize(admin_client, agenda)
    sql("UPDATE agendas SET media_url = %s, media_type = 'video' WHERE id = %s", VIDEO, agenda)
    assert patch_agenda(admin_client, agenda, title="Renamed", media_url=VIDEO)["title"] == "Renamed"
    refused(admin_client, agenda, CAPTIONS, media_url=OTHER)
    refused(admin_client, agenda, CAPTIONS, scheduled_publish_at="")


def test_an_administrator_reopens_an_agenda_whatever_its_recording(admin_client):
    agenda = make_agenda(admin_client)["id"]
    finalize(admin_client, agenda)
    patch_agenda(admin_client, agenda, status="In-Progress Agendas", media_url=VIDEO)
    refused(admin_client, agenda, CAPTIONS, status="Finalized Agendas")


def test_a_new_recording_does_not_keep_the_captions_of_the_old_one(admin_client):
    agenda = make_agenda(admin_client)["id"]

    def captions():
        return tuple(sql("SELECT media_captions_name, media_captions_vtt, media_captions_confirmed FROM agendas WHERE id = %s", agenda))

    sql("UPDATE agendas SET media_captions_name = 'june.vtt', media_captions_vtt = 'WEBVTT' WHERE id = %s", agenda)
    patch_agenda(admin_client, agenda, media_url=VIDEO, media_captions_confirmed=True)
    assert captions() == ("june.vtt", "WEBVTT", True)  # They were waiting for this recording.
    patch_agenda(admin_client, agenda, media_url=f" {VIDEO} ", title="Renamed")
    assert captions() == ("june.vtt", "WEBVTT", True)
    patch_agenda(admin_client, agenda, media_url=OTHER)
    assert captions() == ("", "", False)


def test_recordings_need_a_web_address(admin_client):
    agenda = make_agenda(admin_client)["id"]
    refused(admin_client, agenda, "Enter a web address", media_url="javascript:alert(1)")
    refused(admin_client, agenda, "Enter a web address", media_url="https://example.org/\\x")
