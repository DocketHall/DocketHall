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
"""Starting and deleting meetings, and the lists that staff, the council and the public see."""

import json

import pytest

from app.dates import in_words
from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import audits, staff, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree


def backlog(client):
    return ok(client.get("/api/agendas/backlog"))


def attach(client, agenda, index, text):
    item = agenda["items"][index]["id"]
    ok(client.post(f"/api/agendas/{agenda['id']}/items/{item}/documents", files={"file": ("memo.txt", text, "text/plain")}), 201)


def test_deleting_a_meeting_keeps_the_items_that_are_nowhere_else(admin_client):
    other = make_agenda(admin_client, "roll call ")
    agenda = make_agenda(admin_client, "Roll Call", "Paving", "Followed up", "Parks", "Follow-up", title="June")
    ok(admin_client.post("/api/agendas/backlog", json={"title": "Call them", "source_item_id": agenda["items"][2]["id"]}), 201)
    sql("UPDATE agenda_items SET source_item_id = %s WHERE id = %s", other["items"][0]["id"], agenda["items"][4]["id"])
    attach(admin_client, agenda, 1, b"of the only one")
    ok(admin_client.post("/api/agendas/backlog", json={"title": "Earlier"}), 201)

    assert ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}")) == {
        "deleted": True, "id": agenda["id"], "moved_to_backlog": 4, "folder": f"From: June ({in_words(agenda['meeting_date'])})"}
    kept = {i["title"]: i for i in backlog(admin_client)}
    assert set(kept) == {"Call them", "Earlier", "Paving", "Followed up", "Parks", "Follow-up"}
    assert kept["Paving"]["folder"] == f"From: June ({in_words(agenda['meeting_date'])})"
    assert (kept["Paving"]["target_body"], kept["Paving"]["todo_status"]) == ("City Council", "open")
    positions = dict(tuple(sql("SELECT json_object_agg(title, position) FROM agenda_items WHERE agenda_id IS NULL"))[0])
    assert positions["Earlier"] < positions["Paving"] < positions["Parks"]
    assert [raw for raw in stored().values() if raw.startswith(b"of the")] == [b"of the only one"]
    assert audits("agenda.deleted") == [("admin", "agenda.deleted", "agendas", str(agenda["id"]))]


@pytest.mark.parametrize("own", [{"recommended_motion": "Approve $5,000"}, {"fiscal_impact": "$5,000"}, {"presenter": "Pat Lee"}, None])
def test_an_item_with_something_of_its_own_is_kept(admin_client, own):
    make_agenda(admin_client, "Paving")
    agenda = make_agenda(admin_client, "Paving")
    if own:
        ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json=own))
    else:
        attach(admin_client, agenda, 0, b"the only copy")
    assert ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}"))["moved_to_backlog"] == 1
    assert [i["title"] for i in backlog(admin_client)] == ["Paving"]
    assert own or b"the only copy" in stored().values()


def test_deleting_a_meeting_whose_items_are_all_elsewhere_moves_nothing(admin_client):
    agenda = make_agenda(admin_client, "Paving")
    ok(admin_client.post(f"/api/agendas/{agenda['id']}/clone"), 201)
    result = ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}"))
    assert (result["moved_to_backlog"], result["folder"]) == (0, "")
    assert backlog(admin_client) == []


def test_meetings_are_not_deleted_in_the_demo(admin_client, monkeypatch):
    agenda = make_agenda(admin_client)["id"]
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.delete(f"/api/agendas/{agenda}").status_code == 403
    assert get_agenda(admin_client, agenda)["id"] == agenda


def test_a_new_meeting_needs_a_title_a_known_body_and_a_real_template(admin_client):
    def refused(**fields):
        res = admin_client.post("/api/agendas", json={"title": "June", "body": "City Council", "meeting_date": "2027-06-01", **fields})
        return res.status_code, res.json()["detail"]

    status, problems = refused(title=" ", body=" ")
    assert (status, [problem["loc"][-1] for problem in problems]) == (422, ["title", "body"])
    assert refused(body="Unknown", template_id=99999999) == (400, "Body must be one of the configured agenda bodies")
    assert refused(template_id=99999999) == (404, "Template not found")
    assert ok(admin_client.get("/api/agendas")) == []


def test_a_new_meeting_starts_with_the_citys_usual_time_and_first_category(admin_client):
    ok(admin_client.put("/api/agendas/preferences", json={"meeting_time": "18:30", "categories": [{"name": "Drafts"}]}))
    agenda = make_agenda(admin_client, title=" June ")
    assert (agenda["title"], agenda["meeting_time"], agenda["status"]) == ("June", "18:30", "Drafts")
    assert make_agenda(admin_client, meeting_time=" ")["meeting_time"] == ""
    assert ok(admin_client.post(f"/api/agendas/{agenda['id']}/clone"), 201)["status"] == "Drafts"


def test_template_items_without_a_title_are_numbered(admin_client):
    template = sql("INSERT INTO agenda_templates (name, items) VALUES ('Short', %s::jsonb) RETURNING id",
                   json.dumps([{"title": "Roll call", "section": " Opening "}, {}]))[0]
    agenda = make_agenda(admin_client, template_id=template)
    assert [(i["position"], i["title"], i["section"]) for i in agenda["items"]] == [(1, "Roll call", "Opening"), (2, "Item 2", "")]
    assert agenda["activity_log"][0]["note"] == "From template: Short"


@pytest.mark.parametrize("path", ["clone", "save-template"])
def test_a_missing_meeting_cannot_be_copied(admin_client, path):
    res = admin_client.post(f"/api/agendas/99999999/{path}", json={"name": "X"})
    assert (res.status_code, res.json()["detail"]) == (404, "Agenda not found")


def test_starting_and_copying_meetings_is_recorded(admin_client):
    agenda = make_agenda(admin_client)["id"]
    copy = ok(admin_client.post(f"/api/agendas/{agenda}/clone"), 201)
    ok(admin_client.post(f"/api/agendas/{agenda}/save-template", json={"name": "Usual"}), 201)
    assert copy["activity_log"][0]["note"] == f"Cloned from agenda #{agenda}"
    assert audits("agenda.") == [
        ("admin", "agenda.created", "agendas", str(agenda)), ("admin", "agenda.cloned", "agendas", str(copy["id"])),
        ("admin", "agenda.template_saved", "agendas", str(agenda))]


# ------------------------------------------------------------------ lists


def test_the_public_and_the_council_see_only_published_meetings(admin_client, anon_client, api_app):
    draft, first, second = (make_agenda(admin_client, "Budget", "Parks", meeting_date=f"2027-0{n}-01") for n in (3, 4, 5))
    attach(admin_client, first, 0, b"Text")
    attach(admin_client, first, 0, b"More")
    for agenda in (second, first):
        finalize(admin_client, agenda["id"])
    patch_agenda(admin_client, first["id"], media_url="https://example.org/a.mp3", media_type="audio",
                 media_transcript="Text", media_captions_confirmed=True)
    listed = ok(anon_client.get("/api/agendas/public"))["items"]
    assert [a["id"] for a in listed] == [second["id"], first["id"]]
    assert (listed[1]["item_count"], listed[1]["doc_count"], listed[1]["has_transcript"], listed[1]["has_captions"]) == (2, 2, True, False)
    council = staff(api_app, "agendas.view")
    assert [a["id"] for a in ok(council.get("/api/agendas/council?limit=1&offset=1"))] == [first["id"]]
    assert {a["id"] for a in ok(admin_client.get("/api/agendas"))} == {draft["id"], first["id"], second["id"]}
    drafts = ok(admin_client.get("/api/agendas", params={"status": draft["status"]}))
    assert [(a["id"], a["item_count"], a["doc_count"]) for a in drafts] == [(draft["id"], 2, 0)]


def test_the_roster_has_council_accounts_and_earlier_voters_once(admin_client, api_app):
    staff(api_app, role="council_member")
    account = sql("SELECT username FROM users WHERE role = 'council_member'")[0]
    agenda = make_agenda(admin_client, "Budget")
    ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json={"minutes_roll_call": [
        {"member": f" {account.upper()} ", "vote": "aye"}, {"member": "Pat Lee", "vote": "aye"}]}))
    assert ok(admin_client.get("/api/agendas/council-members")) == {"members": ["Pat", "Pat Lee"]}, "the account is named Pat"


def test_the_passage_history_lists_ordinances_and_resolutions(admin_client):
    agenda = make_agenda(admin_client, "Ordinance on fences", "Paving", "A RESOLUTION", "Rental rules", title="June")
    ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][3]['id']}",
                          json={"ordinance_number": "ORD-9", "minutes_vote": "3-0"}))
    items = ok(admin_client.get("/api/agendas/ordinance-history"))["items"]
    assert [i["title"] for i in items] == ["Rental rules", "A RESOLUTION", "Ordinance on fences"]
    assert items[0] == {
        "item_id": agenda["items"][3]["id"], "ordinance_number": "ORD-9", "title": "Rental rules", "minutes_action": "",
        "minutes_motion_by": "", "minutes_second_by": "", "minutes_vote": "3-0", "minutes_roll_call": [],
        "agenda_id": agenda["id"], "agenda_title": "June", "body": "City Council", "meeting_date": agenda["meeting_date"]}


def test_an_upgrade_writes_the_dates_of_older_folders_in_words(admin_client):
    from app.db import pool
    from app.modules.agendas import migrations

    folders = {
        "From: June (2027-03-05)": "From: June (5 Mar 2027)", "From: June (2027-13-45)": "From: June (2027-13-45)",
        "From: June": "From: June", "Roads (2027-03-05)": "Roads (2027-03-05)", "From: June (5 Mar 2027)": "From: June (5 Mar 2027)",
    }
    items = make_agenda(admin_client, *folders)["items"]
    for item, folder in zip(items, folders, strict=True):
        sql("UPDATE agenda_items SET folder = %s WHERE id = %s", folder, item["id"])
    with pool.connection() as conn:
        migrations._write_folder_dates_in_words(conn)
    now = {item["title"]: sql("SELECT folder FROM agenda_items WHERE id = %s", item["id"])[0] for item in items}
    assert now == folders
