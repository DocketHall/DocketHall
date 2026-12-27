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


"""Agendas that are finalized and minutes that are approved stay as they are."""

import pytest

from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import staff
from tests.support.payments import ok
from tests.support.questions import agree


@pytest.fixture()
def clerk(api_app):
    """May do everything with agendas, but is not an administrator."""
    return staff(api_app, "agendas.manage")


def finish(admin, agenda, kind):
    return finalize(admin, agenda["id"]) if kind == "packet" else patch_agenda(admin, agenda["id"], meeting_date=HELD, minutes_status="approved")


def upload_pdf(client, agenda, kind):
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Signed")
        raw = pdf.tobytes()
    return agree(client, "POST", f"/api/agendas/{agenda['id']}/{kind}-pdf", files={"file": ("signed.pdf", raw, "application/pdf")})


@pytest.mark.parametrize("kind", ["packet", "minutes"])
def test_only_an_administrator_replaces_a_finished_pdf(admin_client, clerk, monkeypatch, kind):
    monkeypatch.setattr("app.pdf_accessibility.companions.enforce_pdf_upload_policy", lambda *a, **kw: None)  # Accepts a PDF without tags.
    agenda = make_agenda(admin_client, "Budget")
    ok(upload_pdf(clerk, agenda, kind))
    finish(admin_client, agenda, kind)
    before = get_agenda(admin_client, agenda["id"])
    assert upload_pdf(clerk, agenda, kind).status_code == 409
    assert clerk.delete(f"/api/agendas/{agenda['id']}/{kind}-pdf").status_code == 409
    assert get_agenda(admin_client, agenda["id"]) == before
    ok(upload_pdf(admin_client, agenda, kind))
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}/{kind}-pdf"))


@pytest.mark.parametrize("kind", ["packet", "minutes"])
def test_only_an_administrator_deletes_a_finished_agenda(admin_client, clerk, kind):
    draft, finished = make_agenda(admin_client, "Budget"), make_agenda(admin_client, "Budget")
    finish(admin_client, finished, kind)
    ok(agree(clerk, "DELETE", f"/api/agendas/{draft['id']}"))
    assert clerk.delete(f"/api/agendas/{finished['id']}").status_code == 403
    ok(agree(admin_client, "DELETE", f"/api/agendas/{finished['id']}"))


def test_one_finished_agenda_leaves_another_open(admin_client, anon_client, clerk):
    """Drafts on both sides, so that it does not matter which one the database finds first."""
    drafts = [make_agenda(admin_client, "Budget")["id"]]
    for kind in ("packet", "minutes"):
        finish(admin_client, make_agenda(admin_client, "Budget"), kind)
        drafts.append(make_agenda(admin_client, "Budget")["id"])
    for draft in drafts:
        assert anon_client.get(f"/api/agendas/public/{draft}/packet.pdf").status_code == 403
        ok(clerk.post(f"/api/agendas/{draft}/items", json={"title": "Paving"}), 201)
    assert clerk.post("/api/agendas/999999/items", json={"title": "Paving"}).status_code == 404


def test_a_draft_does_not_replace_approved_minutes(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    patch_agenda(admin_client, agenda["id"], meeting_date=HELD, minutes_status="approved", minutes_notes="Final")
    assert admin_client.post(f"/api/agendas/{agenda['id']}/generate-minutes-draft").status_code == 409
    assert get_agenda(admin_client, agenda["id"])["minutes_notes"] == "Final"


@pytest.mark.parametrize("finalized", [False, True])
def test_minutes_are_sent_only_to_an_agenda_that_is_still_open(admin_client, finalized):
    source, target = make_agenda(admin_client, "Budget"), make_agenda(admin_client)
    if finalized:
        finalize(admin_client, target["id"])
    res = admin_client.post(f"/api/agendas/{source['id']}/minutes/send-for-approval", json={"target_agenda_id": target["id"]})
    assert res.status_code == (400 if finalized else 201), res.text
    assert len(get_agenda(admin_client, target["id"])["items"]) == (0 if finalized else 1)


CHANGES = {
    "upload": lambda c, url, doc: c.post(url + "/documents", files={"file": ("map.txt", b"Map", "text/plain")}),
    "write": lambda c, url, doc: c.post(url + "/text-documents", json={"title": "Memo", "content": "Text"}),
    "generate": lambda c, url, doc: c.post(url + "/generate-document", json={"title": "Resolution", "body": "Text"}),
    "rename": lambda c, url, doc: c.patch(f"{url}/documents/{doc}", json={"title": "Other"}),
    "rewrite": lambda c, url, doc: c.patch(f"{url}/documents/{doc}", json={"content": "Other"}),
    "delete": lambda c, url, doc: agree(c, "DELETE", f"{url}/documents/{doc}"),
}


@pytest.mark.parametrize("change", CHANGES)
def test_documents_of_a_finalized_agenda_do_not_change(admin_client, change):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    doc = ok(CHANGES["write"](admin_client, url, None), 201)["items"][0]["documents"][0]["id"]
    assert CHANGES[change](admin_client, url, doc).status_code in (200, 201)
    doc = ok(CHANGES["write"](admin_client, url, None), 201)["items"][0]["documents"][-1]["id"]
    finalize(admin_client, agenda["id"])
    before = get_agenda(admin_client, agenda["id"])["items"]
    assert CHANGES[change](admin_client, url, doc).status_code == 400
    assert get_agenda(admin_client, agenda["id"])["items"] == before


def test_browsers_do_not_keep_a_document_only_staff_may_open(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    doc = ok(CHANGES["write"](admin_client, url, None), 201)["items"][0]["documents"][0]["id"]
    res = admin_client.get(f"/api/agendas/{agenda['id']}/documents/{doc}/pdf")
    assert res.content.startswith(b"%PDF-")
    assert res.headers["cache-control"] == "private, no-store"
