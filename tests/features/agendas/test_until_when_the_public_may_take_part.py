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

"""Written comments close when a meeting starts, speaker sign-up closes after its day, both by the city's clock."""

from datetime import date

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.clock import set_clock
from tests.support.payments import ok, sql

CLOSED = "Written comments for this meeting are closed. Contact the City Clerk."
OVER = "This meeting is over, so speaker sign-up is closed."


def meeting(admin, **fields):
    return finalize(admin, make_agenda(admin, **{"meeting_date": "2026-03-11", **fields})["id"])["id"]


def another_meeting_far_off(admin):
    """So that reading the wrong meeting's date shows."""
    meeting(admin, meeting_date="2090-01-01")


def comment(client, agenda):
    return client.post(f"/api/agendas/public/{agenda}/comments", json={"body": "Please fix the road."})


def sign_up_to_speak(client, agenda):
    return client.post(f"/api/agendas/public/{agenda}/speakers", json={"speaker_name": "Ann Lee", "phone": "555-0100"})


def shown(client, agenda):
    public = ok(client.get(f"/api/agendas/public/{agenda}"))
    return public["comments_open"], public["speakers_open"]


@pytest.mark.parametrize(("meeting_time", "moment", "accepted"), [
    # 6:00 PM in Chicago on 11 March is 23:00 UTC.
    ("6:00 PM", "2026-03-11T22:59:59+00:00", True),
    ("6:00 PM", "2026-03-11T23:00:00+00:00", False),
    ("18:00", "2026-03-11T23:00:00+00:00", False),
    # With no time, comments stay open until the city's day ends.
    ("", "2026-03-12T04:59:59+00:00", True),
    ("", "2026-03-12T05:00:00+00:00", False),
])
def test_comments_close_when_the_meeting_starts(admin_client, applicant_client, monkeypatch, meeting_time, moment, accepted):
    another_meeting_far_off(admin_client)
    agenda = meeting(admin_client, meeting_time=meeting_time)
    set_clock(monkeypatch, moment)
    res = comment(applicant_client, agenda)
    if accepted:
        assert res.status_code == 201, res.text
    else:
        assert (res.status_code, res.json()["detail"]) == (409, CLOSED)
        assert sql("SELECT count(*) FROM agenda_public_comments") == (0,)
    assert shown(applicant_client, agenda)[0] is accepted


@pytest.mark.parametrize(("moment", "accepted"), [("2026-03-12T04:59:59+00:00", True), ("2026-03-12T05:00:00+00:00", False)])
def test_speaker_sign_up_stays_open_through_the_day_of_the_meeting(admin_client, anon_client, monkeypatch, moment, accepted):
    another_meeting_far_off(admin_client)
    agenda = meeting(admin_client, meeting_time="6:00 PM")
    set_clock(monkeypatch, moment)
    res = sign_up_to_speak(anon_client, agenda)
    if accepted:
        assert res.status_code == 201, res.text
    else:
        assert (res.status_code, res.json()["detail"]) == (409, OVER)
        assert sql("SELECT count(*) FROM agenda_speakers") == (0,)
    assert shown(anon_client, agenda)[1] is accepted


def test_nobody_signs_up_for_an_agenda_that_is_not_published(admin_client, anon_client):
    draft = make_agenda(admin_client, meeting_date="2090-01-01")["id"]
    res = sign_up_to_speak(anon_client, draft)
    assert (res.status_code, res.json()["detail"]) == (404, "Agenda not found")


def test_a_meeting_with_no_date_takes_both(admin_client, anon_client, applicant_client):
    agenda = meeting(admin_client)
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", agenda)
    assert shown(anon_client, agenda) == (True, True)
    assert comment(applicant_client, agenda).status_code == 201
    assert sign_up_to_speak(anon_client, agenda).status_code == 201


def test_the_public_list_says_which_meetings_are_still_to_come(admin_client, anon_client, monkeypatch):
    days = ("2026-03-10", "2026-03-11", "2026-03-12")
    made = {meeting(admin_client, meeting_date=day): day for day in days}
    undated = meeting(admin_client)
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", undated)
    # The evening of 11 March in Chicago, which is already the 12th in UTC.
    set_clock(monkeypatch, "2026-03-12T03:00:00+00:00")
    listed = ok(anon_client.get("/api/agendas/public"))["items"]
    assert {a["id"]: a["upcoming"] for a in listed} == {
        **{number: date.fromisoformat(day) >= date(2026, 3, 11) for number, day in made.items()}, undated: False,
    }
