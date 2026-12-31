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

"""An agenda that publishes by itself. Nobody is asked at that time, so what joins it is checked when it comes."""
import io

import pymupdf
import pytest
from PIL import Image

from tests.support.agendas import get_agenda, make_agenda, patch_agenda
from tests.support.complaints import audits, staff
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree


def _picture():
    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, "PNG")
    return out.getvalue()


def _untagged_pdf():
    """It opens, but a screen reader finds nothing to hold on to."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Bid for paving")
    return doc.tobytes()


PDF = ("plan.pdf", _untagged_pdf(), "application/pdf")
PHOTO = ("photo.png", _picture(), "image/png")


@pytest.fixture()
def clerk(api_app):
    """May do everything with agendas, but is not an administrator."""
    return staff(api_app, "agendas.manage")


@pytest.fixture()
def scheduled(clerk):
    agenda = make_agenda(clerk, "Paving")
    return patch_agenda(clerk, agenda["id"], scheduled_publish_at="2090-01-01T12:00:00Z")


def attach(client, agenda, file=PDF, **fields):
    item = agenda["items"][0]["id"]
    return client.post(f"/api/agendas/{agenda['id']}/items/{item}/documents", files={"file": file}, data=fields)


def draft_with(client, file=PDF):
    agenda = make_agenda(client, "Parks")
    return ok(attach(client, agenda, file), 201)


def names(client, agenda):
    return [item["title"] for item in get_agenda(client, agenda["id"])["items"]]


def test_a_pdf_that_fails_the_checks_is_refused_at_once(clerk, scheduled):
    assert attach(clerk, scheduled).status_code == 422
    assert get_agenda(clerk, scheduled["id"])["items"][0]["documents"] == []
    patch_agenda(clerk, scheduled["id"], scheduled_publish_at="")
    ok(attach(clerk, scheduled), 201)


def test_an_administrator_gives_a_reason_which_is_kept(admin_client, scheduled):
    assert attach(admin_client, scheduled).status_code == 409
    item = scheduled["items"][0]["id"]
    ok(agree(admin_client, "POST", f"/api/agendas/{scheduled['id']}/items/{item}/documents", files={"file": PDF},
             reason="The bidder sent it this way"), 201)
    assert audits("pdf.accessibility_override")


def test_a_picture_needs_its_description(clerk, scheduled):
    refused = attach(clerk, scheduled, PHOTO)
    assert refused.status_code == 400 and "publishes by itself" in refused.text
    agenda = ok(attach(clerk, scheduled, PHOTO, alt_text="The new park"), 201)
    [item] = agenda["items"]
    url = f"/api/agendas/{agenda['id']}/items/{item['id']}/documents/{item['documents'][0]['id']}"
    assert clerk.patch(url, json={"alt_text": ""}).status_code == 400
    ok(clerk.patch(url, json={"title": "Park"}))
    assert ok(clerk.patch(url, json={"alt_text": "The old park"}))["items"][0]["documents"][0]["alt_text"] == "The old park"


@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("file, status", [(PDF, 422), (PHOTO, 400)])
def test_an_item_does_not_bring_such_a_file_from_another_agenda(clerk, scheduled, copy, file, status):
    draft = draft_with(clerk, file)
    item = draft["items"][0]["id"]
    target = {"target_agenda_id": scheduled["id"], "copy": copy}
    assert clerk.post(f"/api/agendas/{draft['id']}/items/{item}/move", json=target).status_code == status
    assert clerk.post(f"/api/agendas/{draft['id']}/sections/move", json={**target, "section": "New Business"}).status_code == status
    assert names(clerk, scheduled) == ["Paving"] and names(clerk, draft) == ["Parks"]
    patch_agenda(clerk, scheduled["id"], scheduled_publish_at="")
    ok(clerk.post(f"/api/agendas/{draft['id']}/items/{item}/move", json=target))
    assert names(clerk, scheduled) == ["Paving", "Parks"]
    assert names(clerk, draft) == (["Parks"] if copy else [])


@pytest.mark.parametrize("copy", [False, True])
def test_an_item_does_not_bring_such_a_file_from_the_backlog(clerk, scheduled, copy):
    draft = draft_with(clerk)
    item = draft["items"][0]["id"]
    ok(clerk.post(f"/api/agendas/{draft['id']}/items/{item}/move-to-backlog"))
    body = {"target_agenda_id": scheduled["id"], "copy": copy}
    assert clerk.post(f"/api/agendas/backlog/{item}/assign", json=body).status_code == 422
    assert names(clerk, scheduled) == ["Paving"]


def test_items_without_files_join_it_as_before(clerk, scheduled):
    """Also when a file that is there already was accepted although it fails: only what comes is looked at."""
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "VALUES (%s, 1, 'Old', 'old.pdf', 'application/pdf', 1, 'x', 'none')", scheduled["items"][0]["id"])
    other = make_agenda(clerk, "Parks")
    ok(clerk.post(f"/api/agendas/{other['id']}/items/{other['items'][0]['id']}/move", json={"target_agenda_id": scheduled["id"]}))
    assert names(clerk, scheduled) == ["Paving", "Parks"]


def test_removing_the_uploaded_packet_brings_back_the_files_it_stood_for(clerk):
    draft = draft_with(clerk)
    sql("UPDATE agendas SET uploaded_packet_key = 'k', uploaded_packet_name = 'packet.pdf' WHERE id = %s", draft["id"])
    patch_agenda(clerk, draft["id"], scheduled_publish_at="2090-01-01T12:00:00Z")
    assert agree(clerk, "DELETE", f"/api/agendas/{draft['id']}/packet-pdf").status_code == 422
    assert sql("SELECT uploaded_packet_key FROM agendas WHERE id = %s", draft["id"]) == ("k",)


def test_an_accepted_proposal_does_not_bring_such_a_file(api_app, clerk, admin_client, scheduled):
    member = staff(api_app, "agendas.submit", role="council_member")
    url = "/api/agendas/council/submissions"
    proposal = ok(member.post(url, json={"title": "Dog park", "description": "Near the river"}), 201)["id"]
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "advisory"}))
    ok(member.post(f"{url}/{proposal}/documents", files={"file": PDF}), 201)
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}))
    accept = {"agenda_id": scheduled["id"]}
    assert clerk.post(f"{url}/{proposal}/accept", json=accept).status_code == 422
    assert names(clerk, scheduled) == ["Paving"]
    patch_agenda(clerk, scheduled["id"], scheduled_publish_at="")
    ok(clerk.post(f"{url}/{proposal}/accept", json=accept))


def test_a_file_that_joins_an_accepted_proposal_later_is_checked_too(api_app, clerk, scheduled):
    """The member sent it, or staff added it themselves. A proposal has nowhere to describe a picture."""
    member = staff(api_app, "agendas.submit", role="council_member")
    url = "/api/agendas/council/submissions"
    proposal = ok(member.post(url, json={"title": "Dog park", "description": "Near the river"}), 201)["id"]
    ok(clerk.post(f"{url}/{proposal}/accept", json={"agenda_id": scheduled["id"]}))
    sent = ok(member.post(f"{url}/{proposal}/documents", files={"file": PHOTO}), 201)["id"]

    def approve():
        return clerk.post(f"{url}/{proposal}/documents/{sent}/approve")

    def add():
        return clerk.post(f"{url}/{proposal}/documents", files={"file": PHOTO})

    assert [approve().status_code, add().status_code] == [400, 400]
    assert get_agenda(clerk, scheduled["id"])["items"][1]["documents"] == []
    patch_agenda(clerk, scheduled["id"], scheduled_publish_at="")
    ok(approve())
    ok(add(), 201)
    assert len(get_agenda(clerk, scheduled["id"])["items"][1]["documents"]) == 2


def test_minutes_sent_for_approval_are_checked_too(clerk, admin_client, scheduled):
    held = make_agenda(clerk, "Roll Call", meeting_date=day(-10))
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "advisory"}))
    ok(clerk.post(f"/api/agendas/{held['id']}/minutes-pdf", files={"file": PDF}))
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}))
    send = f"/api/agendas/{held['id']}/minutes/send-for-approval"
    assert clerk.post(send, json={"target_agenda_id": scheduled["id"]}).status_code == 422
    assert names(clerk, scheduled) == ["Paving"]
    ok(agree(clerk, "DELETE", f"/api/agendas/{held['id']}/minutes-pdf"))
    ok(clerk.post(send, json={"target_agenda_id": scheduled["id"]}), 201)
    assert len(names(clerk, scheduled)) == 2


def test_a_file_on_its_way_when_the_time_is_set_is_sent_again(clerk, monkeypatch):
    from app.modules.agendas import item_documents

    agenda = make_agenda(clerk, "Paving")
    store = item_documents.staged_object

    def scheduled_meanwhile(*args, **kwargs):
        sql("UPDATE agendas SET scheduled_publish_at = '2090-01-01' WHERE id = %s", agenda["id"])
        return store(*args, **kwargs)

    monkeypatch.setattr(item_documents, "staged_object", scheduled_meanwhile)
    refused = attach(clerk, agenda)
    assert refused.status_code == 409 and "scheduled" in refused.json()["detail"]
    assert get_agenda(clerk, agenda["id"])["items"][0]["documents"] == []


def test_minutes_can_be_taken_off_a_scheduled_agenda_whatever_its_files(clerk):
    """Only the packet stood for the files of the items."""
    draft = draft_with(clerk)
    sql("UPDATE agendas SET scheduled_publish_at = '2090-01-01', uploaded_minutes_key = 'k', uploaded_minutes_name = 'minutes.pdf' "
        "WHERE id = %s", draft["id"])
    ok(agree(clerk, "DELETE", f"/api/agendas/{draft['id']}/minutes-pdf"))
    ok(agree(clerk, "DELETE", f"/api/agendas/{draft['id']}/packet-pdf"))
