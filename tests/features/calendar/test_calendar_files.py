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


"""Files that add an event to a resident's own calendar."""

from datetime import date, timedelta

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.modules import switch_off
from tests.support.payments import ok, sql


@pytest.mark.parametrize("newline", ["\r", "\n", "\r\n"])
def test_text_cannot_add_lines_to_the_file(admin_client, anon_client, newline):
    text = f"Fair{newline}ATTENDEE:pat@example.com"
    event = ok(admin_client.post("/api/calendar/events", json={
        "title": text, "event_date": "2030-01-15", "location": text, "description": text}), 201)
    res = anon_client.get("/api/calendar/public/ics", params={"kind": "event", "item_id": event["id"]})
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    lines = res.text.splitlines()
    assert [line.split(":")[0] for line in lines[-5:]] == ["SUMMARY", "LOCATION", "DESCRIPTION", "END", "END"]
    assert "SUMMARY:Fair\\nATTENDEE:pat@example.com" in lines


def followed(client, **params):
    res = client.get("/api/calendar/public/feed.ics", params=params)
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/calendar")
    return res.text.split("\r\n")


def titles(lines):
    return sorted(line.removeprefix("SUMMARY:") for line in lines if line.startswith("SUMMARY:"))


@pytest.fixture()
def busy_city(admin_client):
    """Two boards with a published meeting each, a draft, and events that are public, for staff, recent and old."""
    sql("DELETE FROM agendas")
    sql("DELETE FROM calendar_events")
    ids = {}
    for body, published in (("City Council", True), ("Parks Committee", True), ("Planning Commission", False)):
        ids[body] = make_agenda(admin_client, title="Regular Meeting", body=body, meeting_date="2040-01-15", meeting_time="7:00 PM")["id"]
        if published:
            finalize(admin_client, ids[body])
    for title, day, public in (("Fair", "2040-02-01", True), ("Staff day", "2040-02-02", False),
                               ("Last month", str(date.today() - timedelta(days=40)), True), ("Long ago", str(date.today() - timedelta(days=70)), True)):
        ok(admin_client.post("/api/calendar/events", json={"title": title, "event_date": day, "is_public": public}), 201)
    return ids


def test_an_app_can_follow_all_that_is_public(anon_client, busy_city):
    lines = followed(anon_client)
    assert titles(lines) == ["City Council: Regular Meeting", "Fair", "Last month", "Parks Committee: Regular Meeting"]
    assert lines.count("BEGIN:VCALENDAR") == 1 and lines.count("BEGIN:VEVENT") == lines.count("END:VEVENT") == 4
    # The same mark as in the file of the one meeting, so that an app knows that they are one.
    assert f"UID:meeting-{busy_city['City Council']}@dockethall" in lines


def test_an_app_can_follow_one_board(anon_client, busy_city):
    lines = followed(anon_client, board="Parks Committee")
    assert titles(lines) == ["Parks Committee: Regular Meeting"]
    assert any(line.startswith("X-WR-CALNAME:") and line.endswith(": Parks Committee") for line in lines)
    assert titles(followed(anon_client, board="Planning Commission")) == []
    assert ok(anon_client.get("/api/calendar/public"))["boards"] == ["City Council", "Parks Committee"]


def test_a_cancelled_meeting_stays_and_says_so(anon_client, busy_city):
    sql("UPDATE agendas SET cancelled_at = now() WHERE id = %s", busy_city["City Council"])
    assert "City Council: Cancelled: Regular Meeting" in titles(followed(anon_client))


def test_hidden_agendas_are_not_in_the_calendar_to_follow(anon_client, busy_city):
    switch_off(None, "agendas")
    assert titles(followed(anon_client)) == ["Fair", "Last month"]
    assert ok(anon_client.get("/api/calendar/public"))["boards"] == []
