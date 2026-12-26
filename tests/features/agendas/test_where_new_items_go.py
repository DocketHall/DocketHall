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

"""A new item stays ahead of the adjournment, however it arrives."""
import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.payments import ok


def meeting(client, *extra):
    agenda = make_agenda(client)
    url = f"/api/agendas/{agenda['id']}/items"
    for title, section in (("Call to order", "Opening"), ("Reports", "New Business"), ("Adjournment", "Closing"), *extra):
        ok(client.post(url, json={"title": title, "section": section}), 201)
    return agenda["id"]


def add(client, agenda_id, title, section=""):
    ok(client.post(f"/api/agendas/{agenda_id}/items", json={"title": title, "section": section}), 201)


def titles(client, agenda_id):
    items = get_agenda(client, agenda_id)["items"]
    assert [i["position"] for i in items] == list(range(1, len(items) + 1))
    return [i["title"] for i in items]


def item_id(client, agenda_id, title):
    return next(i["id"] for i in get_agenda(client, agenda_id)["items"] if i["title"] == title)


def test_a_new_item_goes_before_the_adjournment(admin_client):
    agenda_id = meeting(admin_client)
    add(admin_client, agenda_id, "Loose")
    add(admin_client, agenda_id, "Parks", "Old Business")
    add(admin_client, agenda_id, "Notices", "Closing")
    add(admin_client, agenda_id, "Salt", "New Business")
    assert titles(admin_client, agenda_id) == [
        "Call to order", "Reports", "Salt", "Loose", "Parks", "Notices", "Adjournment",
    ]


def test_other_meetings_are_left_as_they_are(admin_client):
    other = meeting(admin_client)
    long = make_agenda(admin_client, *(f"Item {n}" for n in range(1, 9)))["id"]
    agenda_id = meeting(admin_client)
    add(admin_client, agenda_id, "Salt")
    assert titles(admin_client, agenda_id) == ["Call to order", "Reports", "Salt", "Adjournment"]
    assert titles(admin_client, other) == ["Call to order", "Reports", "Adjournment"]
    assert titles(admin_client, long) == [f"Item {n}" for n in range(1, 9)]


def test_only_an_adjournment_is_kept_last(admin_client):
    agenda_id = meeting(admin_client)
    add(admin_client, agenda_id, "Motion to Adjourn")
    assert titles(admin_client, agenda_id)[-2:] == ["Adjournment", "Motion to Adjourn"]
    other = make_agenda(admin_client, "Adjourned meeting minutes")["id"]
    add(admin_client, other, "Budget")
    assert titles(admin_client, other) == ["Adjourned meeting minutes", "Budget"]


def test_items_from_elsewhere_go_before_the_adjournment(admin_client):
    target = meeting(admin_client)
    source = make_agenda(admin_client, "Copied", "Moved")["id"]
    for title, copy in (("Copied", True), ("Moved", False)):
        url = f"/api/agendas/{source}/items/{item_id(admin_client, source, title)}/move"
        ok(admin_client.post(url, json={"target_agenda_id": target, "copy": copy}))
    assert titles(admin_client, target)[-3:] == ["Copied", "Moved", "Adjournment"]


def test_sections_from_elsewhere_go_before_the_adjournment(admin_client):
    for copy in (True, False):
        target = meeting(admin_client)
        source = make_agenda(admin_client, "First", "Second")["id"]
        ok(admin_client.post(
            f"/api/agendas/{source}/sections/move",
            json={"section": "New Business", "target_agenda_id": target, "copy": copy},
        ))
        assert titles(admin_client, target)[-3:] == ["First", "Second", "Adjournment"], copy


def test_backlog_items_and_minutes_go_before_the_adjournment(admin_client):
    target = meeting(admin_client)
    backlog = ok(admin_client.post("/api/agendas/backlog", json={"title": "From the backlog", "section": "New Business"}), 201)
    waiting = next(i for i in backlog if i["title"] == "From the backlog")
    ok(admin_client.post(f"/api/agendas/backlog/{waiting['id']}/assign", json={"target_agenda_id": target}))
    earlier = make_agenda(admin_client, "Old item", title="Earlier")["id"]
    ok(admin_client.post(
        f"/api/agendas/{earlier}/minutes/send-for-approval", json={"target_agenda_id": target}
    ), 201)
    found = titles(admin_client, target)
    assert found[:3] == ["Call to order", "Reports", "From the backlog"], found
    assert found[3].startswith("Approve Minutes") and found[4:] == ["Adjournment"], found


@pytest.mark.parametrize(("name", "said"), [
    ("Earlier", "Earlier (January 9, 2031)"),
    ("Earlier — 2031-01-09", "Earlier — 2031-01-09"),
    ("Earlier, January 9, 2031", "Earlier, January 9, 2031"),
])
def test_the_minutes_item_gives_the_date_once(admin_client, name, said):
    target = meeting(admin_client)
    earlier = make_agenda(admin_client, "Old item", title=name, meeting_date="2031-01-09")["id"]
    ok(admin_client.post(f"/api/agendas/{earlier}/minutes/send-for-approval", json={"target_agenda_id": target}), 201)
    assert f"Approve Minutes — {said}" in titles(admin_client, target)


@pytest.mark.parametrize(("name", "said"), [
    ("Council", "Council — Packet (2031-01-09)"),
    ("Council — 2031-01-09", "Council — 2031-01-09 — Packet"),
    ("", "Meeting Agenda — Packet (2031-01-09)"),
])
def test_a_packet_gives_the_date_once(name, said):
    from app.modules.agendas.agenda_pdf.packet_and_minutes import meeting_title

    assert meeting_title({"title": name, "meeting_date": "2031-01-09"}, "Packet") == said
