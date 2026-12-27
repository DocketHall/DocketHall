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

"""Ask City Hall reads the same meetings as the public calendar and the Agendas page."""

from datetime import date

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.assistant import ADMIN, PUBLIC, done
from tests.support.payments import ok, sql

TODAY = date(2030, 1, 5)


@pytest.fixture(autouse=True)
def on_the_fifth_of_january(api_client, monkeypatch):
    from app.modules.calendar import coming_up, handlers

    for module in (coming_up, handlers):
        monkeypatch.setattr(module, "city_today", lambda conn=None: TODAY)


def event(admin, title, day, **fields):
    return ok(admin.post("/api/calendar/events", json={"title": title, "event_date": day, **fields}), 201)["id"]


def meeting(admin, title, day, **fields):
    return finalize(admin, make_agenda(admin, title=title, meeting_date=day, **fields)["id"])["id"]


def listed(user=PUBLIC, **args):
    return [e["title"] for e in done("list_calendar_events", user, **args)["events"]]


def next_one():
    return done("list_calendar_events", PUBLIC)["next_meeting"]


def test_a_published_workshop_before_the_meeting_on_the_calendar_is_the_next_meeting(admin_client, anon_client):
    event(admin_client, "Regular Meeting", "2030-01-12", start_time="18:45", category="Meeting")
    event(admin_client, "Office closed", "2030-01-06", category="Holiday")
    make_agenda(admin_client, title="Unpublished", meeting_date="2030-01-05")
    meeting(admin_client, "Last month", "2030-01-04")
    workshop = meeting(admin_client, "Workshop", "2030-01-06", meeting_time="18:00")

    assert next_one() == {
        "id": None, "agenda_id": workshop, "title": "City Council: Workshop", "event_date": "2030-01-06", "start_time": "6:00 PM",
        "location": "", "category": "Public Meeting", "description": ""}
    on_the_calendar = [i["title"] for i in ok(anon_client.get("/api/calendar/public", params={"month": "2030-01"}))["items"]]
    assert listed() == ["Office closed", "City Council: Workshop", "Regular Meeting"] == on_the_calendar[1:]


def test_a_meeting_on_the_calendar_today_is_next_while_no_agenda_is_sooner(admin_client):
    assert next_one() is None
    meeting(admin_client, "Workshop", "2030-01-06")
    regular = event(admin_client, "Regular Meeting", "2030-01-05", category="Meeting", description="x" * 201)
    sql("UPDATE calendar_events SET category = 'Council meeting' WHERE id = %s", regular)  # as an import may name it
    event(admin_client, "Private Meeting", "2030-01-05", category="Meeting", is_public=False)
    told = next_one()
    assert (told["id"], told["agenda_id"], told["title"], len(told["description"])) == (regular, None, "Regular Meeting", 200)


def test_past_ones_are_found_only_by_their_words_or_from_a_day(admin_client):
    event(admin_client, "Old parade", "2029-07-04")
    meeting(admin_client, "Old workshop", "2029-07-05")
    assert listed() == []
    assert listed(query="OLD") == ["Old parade", "City Council: Old workshop"]
    assert listed(query="workshop") == ["City Council: Old workshop"]
    assert listed(from_date="2029-07-05") == ["City Council: Old workshop"]


def test_twenty_are_listed_and_only_staff_see_private_ones(admin_client):
    sql("INSERT INTO calendar_events (title, event_date, is_public) SELECT 'Fair ' || n, '2030-02-01', n > 1 FROM generate_series(1, 21) n")
    meeting(admin_client, "Workshop", "2030-01-06")
    assert len(listed()) == len(listed(ADMIN)) == 20
    assert listed()[0] == "City Council: Workshop"
    assert "Fair 1" in listed(ADMIN) and "Fair 1" not in listed()


def test_meetings_are_left_out_while_agendas_are_hidden(admin_client):
    meeting(admin_client, "Workshop", "2030-01-06")
    ok(admin_client.patch("/api/modules/admin/agendas", json={"enabled": False}))
    assert (listed(), next_one()) == ([], None)
