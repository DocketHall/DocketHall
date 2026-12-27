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

"""An ordinance goes into the city code after it passes, where the city uses that module, and subscribers hear of it."""
"""What people are told by email when an agenda is published, withdrawn or proposed for."""

import datetime as dt

import pytest

from tests.support.agendas import COMING, HELD, finalize, make_agenda, patch_agenda
from tests.support.complaints import staff
from tests.support.mail import collect, to
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import subscribe

DRAFTS = "In-Progress Agendas"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def preferences(admin, **values):
    ok(admin.put("/api/agendas/preferences", json=values))


def test_the_published_agenda_email_gives_the_date_time_and_place(admin_client, sent):
    preferences(admin_client, meeting_location="Town Hall, 5 Elm St", meeting_time="18:00")
    reader = subscribe("agendas")
    for own_time, said in (("19:30", "7:30 PM"), ("", "6:00 PM")):
        sent.clear()
        finalize(admin_client, make_agenda(admin_client, meeting_date=COMING, meeting_time=own_time)["id"])
        (mail,) = to(sent, reader)
        for line in ("Date: 1 Mar 2090", f"Time: {said}", "Place: Town Hall, 5 Elm St"):
            assert line in mail["body"], mail["body"]


def test_the_published_agenda_email_leaves_out_a_place_nobody_entered(admin_client, sent):
    preferences(admin_client, meeting_location="")
    reader = subscribe("agendas")
    finalize(admin_client, make_agenda(admin_client, meeting_date=COMING)["id"])
    (mail,) = to(sent, reader)
    assert "Date: 1 Mar 2090" in mail["body"] and "Place:" not in mail["body"]


def test_subscribers_hear_that_a_published_agenda_was_withdrawn(admin_client, sent):
    reader = subscribe("agendas")
    agenda = make_agenda(admin_client, title="Budget hearing", meeting_date=COMING)["id"]
    patch_agenda(admin_client, agenda, title="Budget hearings")
    assert to(sent, reader) == []  # nothing was published yet
    finalize(admin_client, agenda)
    sent.clear()
    patch_agenda(admin_client, agenda, meeting_time="18:30")
    assert to(sent, reader) == []  # a correction is not a withdrawal
    patch_agenda(admin_client, agenda, status=DRAFTS)
    (mail,) = to(sent, reader)
    assert "Meeting Agenda Withdrawn: Budget hearings" in mail["subject"]
    assert "contact City Hall" in mail["body"] and "Date: 1 Mar 2090" in mail["body"]


@pytest.mark.parametrize(("days", "told"), [(-1, 0), (0, 1)])
def test_nobody_is_told_that_the_agenda_of_a_past_meeting_was_withdrawn(admin_client, sent, monkeypatch, days, told):
    monkeypatch.setattr("app.modules.agendas.publishing.city_today", lambda conn: dt.date.fromisoformat(HELD))
    reader = subscribe("agendas")
    day = dt.date.fromisoformat(HELD) + dt.timedelta(days=days)
    agenda = make_agenda(admin_client, meeting_date=day.isoformat())["id"]
    finalize(admin_client, agenda)
    sent.clear()
    patch_agenda(admin_client, agenda, status=DRAFTS)
    assert len(to(sent, reader)) == told


def test_agenda_staff_hear_of_a_proposal_while_nobody_is_chosen(admin_client, api_app, sent):
    staff(api_app, "agendas.manage")
    clerk = sql("SELECT email FROM users ORDER BY id DESC LIMIT 1")[0]
    member = staff(api_app, "agendas.submit", role="council_member")
    proposer = sql("SELECT email FROM users ORDER BY id DESC LIMIT 1")[0]
    sent.clear()
    ok(member.post("/api/agendas/council/submissions", json={"title": "Crosswalk"}), 201)
    (mail,) = to(sent, clerk)
    assert "Crosswalk" in mail["subject"] + mail["body"]
    assert "/app#agendas/queue" in mail["body"]
    assert not [m for m in to(sent, proposer) if "/app#agendas/queue" in m["body"]]


@pytest.mark.parametrize(("days", "approved"), [(-1, True), (0, True), (1, False)])
def test_minutes_are_approved_only_once_the_day_of_the_meeting_has_come(admin_client, monkeypatch, days, approved):
    monkeypatch.setattr("app.modules.agendas.editing.city_today", lambda conn: dt.date.fromisoformat(HELD))
    day = dt.date.fromisoformat(HELD) + dt.timedelta(days=days)
    agenda = make_agenda(admin_client, meeting_date=day.isoformat())["id"]
    res = agree(admin_client, "PATCH", f"/api/agendas/{agenda}", json={"minutes_status": "approved"})
    if approved:
        assert ok(res)["minutes_status"] == "approved"
        return
    assert res.status_code == 400
    (problem,) = res.json()["detail"]
    assert problem["loc"][-1] == "minutes_status" and "2 Mar 2026" in problem["msg"]
    assert sql("SELECT minutes_status FROM agendas WHERE id = %s", agenda)[0] != "approved"


def test_minutes_of_a_meeting_without_a_date_can_be_approved(admin_client):
    agenda = make_agenda(admin_client)["id"]
    sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", agenda)  # one saved before a date was asked for
    assert patch_agenda(admin_client, agenda, minutes_status="approved")["minutes_status"] == "approved"


def test_minutes_approved_earlier_do_not_stop_other_changes(admin_client):
    agenda = make_agenda(admin_client, meeting_date=COMING)["id"]
    sql("UPDATE agendas SET minutes_status = 'approved' WHERE id = %s", agenda)
    assert patch_agenda(admin_client, agenda, minutes_status="approved", minutes_notes="Text")["minutes_notes"] == "Text"
