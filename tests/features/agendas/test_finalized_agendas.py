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


"""An agenda the city has finalized keeps its items, and agenda staff need further rights to publish elsewhere."""

import pytest

from app.registry import permission_label
from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.payments import ok
from tests.support.platform import sign_up
from tests.support.questions import agree

CHANGES = {
    "reorder": lambda c, a, items, other: c.post(f"/api/agendas/{a}/items/reorder", json={"item_ids": items[::-1]}),
    "delete": lambda c, a, items, other: agree(c, "DELETE", f"/api/agendas/{a}/items/{items[0]}"),
    "move": lambda c, a, items, other: c.post(f"/api/agendas/{a}/items/{items[0]}/move", json={"target_agenda_id": other}),
    "move to backlog": lambda c, a, items, other: c.post(f"/api/agendas/{a}/items/{items[0]}/move-to-backlog", json={}),
    "move section": lambda c, a, items, other: c.post(f"/api/agendas/{a}/sections/move", json={"section": "New Business", "target_agenda_id": other}),
}


def _finalize_in_a_category_marked(mark):
    """The city can name its own final categories; an agenda can be put in one without the usual finalizing step."""
    def finish(admin, agenda):
        from tests.support.payments import sql

        sql("UPDATE agenda_preferences SET categories = %s::jsonb", f'[{{"name": "Drafts"}}, {{"name": "Adopted", "{mark}": true}}]')
        sql("UPDATE agendas SET status = 'Adopted', finalized_at = NULL WHERE id = %s", agenda)
    return finish


@pytest.mark.parametrize("finish", [finalize, _finalize_in_a_category_marked("warn_on_leave"), _finalize_in_a_category_marked("is_final")],
                         ids=["finalized", "warn_on_leave", "is_final"])
@pytest.mark.parametrize("change", CHANGES)
def test_items_of_a_finalized_agenda_stay_where_they_are(admin_client, change, finish):
    from tests.support.payments import sql

    sql("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT DO NOTHING")
    agenda, other = make_agenda(admin_client, "Budget", "Parks"), make_agenda(admin_client)["id"]
    items = [i["id"] for i in agenda["items"]]
    finish(admin_client, agenda["id"])
    assert CHANGES[change](admin_client, agenda["id"], items, other).status_code == 400
    assert [i["id"] for i in get_agenda(admin_client, agenda["id"])["items"]] == items


@pytest.mark.parametrize("change", CHANGES)
def test_items_of_a_draft_agenda_can_be_changed(admin_client, change):
    agenda, other = make_agenda(admin_client, "Budget", "Parks"), make_agenda(admin_client)["id"]
    items = [i["id"] for i in agenda["items"]]
    ok(CHANGES[change](admin_client, agenda["id"], items, other))
    assert [i["id"] for i in get_agenda(admin_client, agenda["id"])["items"]] != items


@pytest.mark.parametrize(("path", "permission"), [("adopt-to-code", "codification.manage"), ("archive-to-records", "records.manage")])
def test_agenda_staff_need_the_right_to_publish_in_the_code_or_the_records(admin_client, path, permission):
    agenda = make_agenda(admin_client, "Ordinance 12")
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": "9", "title": "Zoning"}), 201)["id"]
    finalize(admin_client, agenda["id"])
    patch_agenda(admin_client, agenda["id"], meeting_date=HELD, minutes_status="approved")
    admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json={"minutes_action": "Passed"})
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/{path}"
    body = {"chapter_id": chapter, "section_number": "9-1", "body": "Text", "ordinance_number": "12"}
    refused = sign_up("non_admin_staff", "agendas.manage").post(url, json=body)
    assert refused.status_code == 403
    assert permission_label(permission) in refused.json()["detail"]
    allowed = agree(sign_up("non_admin_staff", "agendas.manage", permission), "POST", url, json=body)
    assert allowed.status_code in (200, 201), allowed.text
