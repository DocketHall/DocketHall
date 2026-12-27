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

"""The assistant shows agendas, to-dos and proposals to those the screens show them to, and leaves finished agendas alone."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.assistant import ADMIN, PUBLIC, done, plain, refused, staff
from tests.support.days import day
from tests.support.payments import sql


def _tool(name, permission="agendas.manage", **args):
    from app import ai_assistant

    clerk = {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": [permission]}
    return ai_assistant.execute_tool(name, args, clerk)[0]


@pytest.mark.parametrize(("permission", "titles"), [
    ("agendas.manage", {"Culvert plan", "Culvert vote"}),
    ("agendas.submit", {"Culvert vote"}),
])
def test_only_agenda_managers_find_drafts(admin_client, permission, titles):
    make_agenda(admin_client, title="Culvert plan")
    finalize(admin_client, make_agenda(admin_client, title="Culvert vote")["id"])
    found = _tool("search_agendas", permission, query="Culvert")
    assert {a["title"] for a in found["agendas"]} == titles


@pytest.mark.parametrize("mark", ["warn_on_leave", "is_final"])
def test_an_agenda_in_a_final_category_named_by_the_city_cannot_be_changed(admin_client, mark):
    sql("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT DO NOTHING")
    agenda = make_agenda(admin_client, "Budget")
    item = agenda["items"][0]["id"]
    sql("UPDATE agenda_preferences SET categories = %s::jsonb", f'[{{"name": "Adopted", "{mark}": true}}]')
    sql("UPDATE agendas SET status = 'Adopted', finalized_at = NULL WHERE id = %s", agenda["id"])
    for tool, args in (("add_agenda_item", {"title": "Late item"}), ("update_agenda_item", {"item_id": item, "section_name": "Consent Agenda"})):
        res = _tool(tool, agenda_id=agenda["id"], **args)
        assert res["error"].startswith("This agenda is finalized"), (tool, res)
    assert get_agenda(admin_client, agenda["id"])["items"] == agenda["items"]


READERS = [staff("agendas.view"), PUBLIC]


@pytest.mark.parametrize("reader", READERS, ids=["council", "resident"])
def test_others_list_and_open_the_agendas_on_the_public_page(admin_client, anon_client, reader):
    draft = make_agenda(admin_client, "Secret land deal", title="Draft")["id"]
    finalize(admin_client, make_agenda(admin_client, title="Older", meeting_date=day(30))["id"])
    newer = finalize(admin_client, make_agenda(admin_client, "Budget", title="Newer")["id"])["id"]
    public_page = [a["id"] for a in anon_client.get("/api/agendas/public").json()["items"]]
    assert [a["id"] for a in done("list_agendas", reader)["agendas"]] == public_page
    assert [a["id"] for a in done("list_agendas", reader, limit=1)["agendas"]] == [newer]
    assert refused("get_agenda_details", reader, agenda_id=draft) == f"Agenda #{draft} not found"
    assert done("search_agendas", reader, query="Secret land")["agendas"] == []
    told, shown = done("get_agenda_details", reader, agenda_id=newer)["agenda"], anon_client.get(f"/api/agendas/public/{newer}").json()
    assert [plain(i["title"]) for i in told["items"]] == ["Budget"]
    for item, public_item in zip(told["items"], shown["items"], strict=True):
        assert {k: plain(v) if isinstance(v, str) else v for k, v in item.items()} == {field: public_item[field] for field in item}


def test_managers_list_and_open_drafts(admin_client):
    draft = make_agenda(admin_client, "Secret land deal", title="Draft", meeting_date=day(90))["id"]
    final = finalize(admin_client, make_agenda(admin_client)["id"])["id"]
    assert [a["id"] for a in done("list_agendas")["agendas"]] == [draft, final]
    assert [plain(i["title"]) for i in done("get_agenda_details", agenda_id=draft)["agenda"]["items"]] == ["Secret land deal"]
    assert [plain(i["title"]) for i in done("search_agendas", query="land deal")["agendas"][0]["matched_items"]] == ["Secret land deal"]


@pytest.mark.parametrize("reader", READERS, ids=["council", "resident"])
def test_minutes_are_found_by_others_once_approved(admin_client, reader):
    agenda = finalize(admin_client, make_agenda(admin_client, "Budget", title="March")["id"])["id"]
    sql("UPDATE agendas SET uploaded_minutes_name = 'march.pdf', uploaded_minutes_text = 'The zeppelin was discussed' WHERE id = %s", agenda)
    sql("UPDATE agenda_items SET minutes_notes = 'A walrus objected' WHERE agenda_id = %s", agenda)
    for word in ("zeppelin", "walrus"):
        assert done("search_agendas", reader, query=word)["agendas"] == []
        assert [a["id"] for a in done("search_agendas", ADMIN, query=word)["agendas"]] == [agenda]
    (found,) = done("search_agendas", reader, query="March")["agendas"]
    assert (found["uploaded_minutes_name"], found["minutes_excerpt"]) == ("", "")
    sql("UPDATE agendas SET minutes_status = 'approved' WHERE id = %s", agenda)
    (found,) = done("search_agendas", reader, query="zeppelin")["agendas"]
    assert "zeppelin" in found["minutes_excerpt"] and found["matched_items"] == []
    (found,) = done("search_agendas", reader, query="walrus")["agendas"]
    assert [plain(i["title"]) for i in found["matched_items"]] == ["Budget"] and "walrus" not in str(found)


@pytest.mark.parametrize("reader", [*READERS, staff()], ids=["council", "resident", "signed in"])
def test_only_agenda_managers_are_told_the_names_of_uploaded_files(admin_client, reader):
    agenda = finalize(admin_client, make_agenda(admin_client, title="March")["id"])["id"]
    sql("UPDATE agendas SET uploaded_packet_name = 'packet v3.pdf', uploaded_minutes_name = 'minutes v2.pdf', "
        "minutes_status = 'approved' WHERE id = %s", agenda)

    def names(user):
        (found,) = done("search_agendas", user, query="March")["agendas"]
        return found["uploaded_packet_name"], found["uploaded_minutes_name"]

    assert names(reader) == ("", "")
    assert "packet v3.pdf" in names(ADMIN)[0] and "minutes v2.pdf" in names(ADMIN)[1]


def test_only_agenda_managers_list_todos_and_items_on_an_agenda_are_not_todos(admin_client):
    make_agenda(admin_client, "Salt contract")
    done("create_todo", title="Order salt")
    done("create_todo", title="Call the plow driver", notes="Ask about salt")
    done("create_todo", title="Paint the hall")
    assert [plain(t["title"]) for t in done("list_backlog_todos", query="SALT", status="Open")["todos"]] == ["Call the plow driver", "Order salt"]
    assert done("list_backlog_todos", query="salt", status="done")["todos"] == []
    for reader in (*READERS, staff("agendas.submit")):
        refused("list_backlog_todos", reader)


def test_managers_list_every_proposal_and_members_their_own(admin_client):
    member = staff("agendas.submit")
    first = done("propose_agenda_item", member, title="Dog park")["submission_id"]
    second = done("propose_agenda_item", member, title="Skate park")["submission_id"]
    sql("UPDATE council_submissions SET submitted_by = NULL WHERE id = %s", first)
    sql("UPDATE council_submissions SET status = 'declined' WHERE id = %s", second)

    def listed(user, **args):
        return [s["id"] for s in done("list_council_submissions", user, **args)["submissions"]]

    manager = staff("agendas.manage")
    assert listed(manager) == [second, first] and listed(manager, limit=1) == [second]
    assert listed(manager, status="Pending") == [first]
    assert listed(member) == [second] and listed(member, status="pending") == []
    assert listed({**member, "id": None}) == []
    for reader in READERS:
        refused("list_council_submissions", reader)
