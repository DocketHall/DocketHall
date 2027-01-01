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

"""A speaker sign-up is confirmed by email, and can be taken back."""

import re
from app.values.dates import in_words
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.mail import SITE, collect, to
from tests.support.payments import ok, sql
from tests.support.permits import limit_rates

CANCEL = "/api/agendas/public/speaker-signups/cancel"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.fixture()
def agenda(admin_client):
    made = make_agenda(admin_client, "Parks")
    finalize(admin_client, made["id"])
    return made


def sign_up(client, agenda, **over):
    return ok(client.post(f"/api/agendas/public/{agenda['id']}/speakers",
                          json={"speaker_name": "Robin Vale", "email": "robin@example.com", **over}), 201)


def status():
    return sql("SELECT status FROM agenda_speakers ORDER BY id DESC")[0]


def test_the_email_has_a_link_that_cancels(anon_client, agenda, sent):
    made = sign_up(anon_client, agenda, organization="Buy cheap watches", topic_note="http://spam.example")
    (mail,) = to(sent, "robin@example.com")
    assert agenda["title"] in mail["body"] and in_words(agenda["meeting_date"]) in mail["body"]
    for typed in ("Robin", "watches", "spam.example"):
        assert typed not in mail["subject"] + mail["body"]
    link = re.search(rf"{SITE}({CANCEL}\?token=\S+)", mail["body"]).group(1)
    token = parse_qs(urlsplit(link).query)["token"][0]
    assert made["cancel_token"] == token

    page = anon_client.get(link)
    assert page.status_code == 200 and "Cancel My Sign-Up" in page.text and status() == "waiting"
    assert anon_client.post(link).status_code == 200
    assert status() == "cancelled"
    assert anon_client.post(link).status_code == 404
    assert anon_client.get(link).status_code == 404


def test_a_wrong_link_or_a_speaker_already_called_changes_nothing(anon_client, agenda, sent):
    made = sign_up(anon_client, agenda)
    assert anon_client.post(CANCEL, params={"token": "not-the-token"}).status_code == 404
    sql("UPDATE agenda_speakers SET status = 'speaking'")
    assert anon_client.post(CANCEL, params={"token": made["cancel_token"]}).status_code == 404
    assert status() == "speaking"


def test_a_phone_only_sign_up_can_still_be_cancelled_on_the_page(anon_client, agenda, sent):
    made = sign_up(anon_client, agenda, email="", phone="555-0100")
    assert [m for m in sent if "signed up to speak" in m["subject"]] == []
    assert anon_client.post(CANCEL, params={"token": made["cancel_token"]}).status_code == 200


def test_one_address_is_not_flooded(anon_client, agenda, sent, monkeypatch):
    limit_rates(monkeypatch)
    for name in ("Robin Vale", "Sam Vale", "Kit Vale", "Lee Vale"):  # one person cannot sign up twice
        sign_up(anon_client, agenda, speaker_name=name)
    assert len(to(sent, "robin@example.com")) == 3


def test_a_link_cancels_only_its_own_sign_up_and_names_its_own_meeting(admin_client, anon_client, agenda, sent):
    second = make_agenda(admin_client, "Library")
    finalize(admin_client, second["id"])
    first = sign_up(anon_client, second, speaker_name="Sam Vale", email="sam@example.com")
    sign_up(anon_client, second)
    (mail,) = to(sent, "robin@example.com")
    assert second["title"] in mail["body"] and agenda["title"] not in mail["body"]
    assert anon_client.post(CANCEL, params={"token": first["cancel_token"]}).status_code == 200
    assert sql("SELECT string_agg(speaker_name || ' ' || status, ', ' ORDER BY id) FROM agenda_speakers")[0] == (
        "Sam Vale cancelled, Robin Vale waiting")
