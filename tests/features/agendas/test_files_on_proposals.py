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


"""Files on a council member's proposal: who opens them, who is told about them, and when they can be added or removed."""

import io

import pytest
from openpyxl import Workbook

from tests.support.agendas import get_agenda, make_agenda
from tests.support.complaints import staff
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import audits, outgoing_mail, read_stored, stored

URL = "/api/agendas/council/submissions"


@pytest.fixture()
def member(api_app):
    return staff(api_app, "agendas.submit", role="council_member")


@pytest.fixture()
def proposal(member):
    return ok(member.post(URL, json={"title": "Crosswalk"}), 201)["id"]


def attach(client, proposal, name="map.txt", raw=b"Map"):
    return client.post(f"{URL}/{proposal}/documents", files={"file": (name, raw)})


def accept(admin, proposal):
    agenda = make_agenda(admin)
    ok(admin.post(f"{URL}/{proposal}/accept", json={"agenda_id": agenda["id"]}))
    return get_agenda(admin, agenda["id"])


def file_url(proposal, document):
    return f"{URL}/{proposal}/documents/{document}"


def address_of(client):
    return ok(client.get("/api/me"))["email"]


def test_staff_and_the_member_open_a_file_and_nobody_else(api_app, admin_client, anon_client, member, proposal):
    page = f"{file_url(proposal, ok(attach(member, proposal, 'page.txt', b'Two benches'), 201)['id'])}/download"
    for reader in (admin_client, staff(api_app, "agendas.manage"), member):
        res = reader.get(page)
        assert (res.status_code, res.content) == (200, b"Two benches")
        assert res.headers["content-disposition"] == 'inline; filename="page.txt"'
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["cache-control"] == "private, no-store"
    another = staff(api_app, "agendas.submit", role="council_member")
    assert [c.get(page).status_code for c in (another, staff(api_app, "records.manage"), anon_client)] == [403, 403, 401]


def test_a_file_is_only_found_on_its_own_proposal(member, proposal):
    document = ok(attach(member, proposal), 201)["id"]
    other = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    assert member.get(f"{file_url(other, document)}/download").status_code == 404
    assert member.delete(file_url(other, document)).status_code == 404


def test_members_add_files_only_to_their_own_proposals(api_app, member, proposal):
    another = staff(api_app, "agendas.submit", role="council_member")
    theirs = ok(another.post(URL, json={"title": "Bench"}), 201)["id"]
    assert [attach(member, theirs).status_code, attach(another, proposal).status_code] == [403, 403]
    ok(attach(member, proposal, "crosswalk.txt"), 201)
    ok(attach(another, theirs, "bench.txt"), 201)
    assert [[d["filename"] for d in ok(who.get(URL))[0]["documents"]] for who in (member, another)] == [["crosswalk.txt"], ["bench.txt"]]


def test_a_file_from_staff_goes_straight_onto_the_item_of_its_proposal(admin_client, member, proposal):
    bench = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    agendas = [accept(admin_client, p)["id"] for p in (proposal, bench)]
    ok(attach(admin_client, proposal, "crosswalk.txt"), 201)
    ok(attach(admin_client, bench, "bench.txt"), 201)
    items = [get_agenda(admin_client, agenda)["items"][0] for agenda in agendas]
    assert [[d["filename"] for d in item["documents"]] for item in items] == [["crosswalk.txt"], ["bench.txt"]]


@pytest.mark.parametrize("decision, status", [("approve", "approved"), ("decline", "declined")])
def test_deciding_one_late_file_leaves_the_others_waiting(admin_client, member, proposal, decision, status):
    bench = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    accept(admin_client, bench)
    agenda = accept(admin_client, proposal)["id"]
    first, second = (ok(attach(member, proposal, f"{name}.txt", name.encode()), 201)["id"] for name in ("first", "second"))
    assert admin_client.post(f"{file_url(bench, second)}/{decision}").status_code == 404
    ok(admin_client.post(f"{file_url(proposal, second)}/{decision}"))
    files = next(p for p in ok(member.get(URL)) if p["id"] == proposal)["documents"]
    assert {d["id"]: d["approval_status"] for d in files} == {first: "pending", second: status}
    added = [d["filename"] for d in get_agenda(admin_client, agenda)["items"][0]["documents"]]
    assert added == (["second.txt"] if decision == "approve" else [])
    if added:
        assert read_stored(sql("SELECT object_key FROM agenda_documents")[0]) == b"second"


def test_an_empty_file_is_refused(member, proposal):
    refused = attach(member, proposal, "empty.txt", b"")
    assert (refused.status_code, refused.json()["detail"]) == (400, "Uploaded file is empty")


def test_an_office_file_is_checked_like_a_pdf(admin_client, member, proposal):
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}))
    raw = io.BytesIO()
    Workbook().save(raw)
    refused = attach(member, proposal, "costs.xlsx", raw.getvalue())
    assert refused.status_code == 422 and "send it to the clerk" in refused.json()["detail"]
    assert sql("SELECT count(*) FROM council_submission_documents") == (0,)


def test_a_member_removes_one_file_while_the_proposal_waits(api_app, admin_client, member, proposal):
    before = stored()
    wrong, right = (ok(attach(member, proposal, name), 201)["id"] for name in ("wrong.txt", "right.txt"))
    another = staff(api_app, "agendas.submit", role="council_member")
    assert another.delete(file_url(proposal, wrong)).status_code == 403
    ok(agree(member, "DELETE", file_url(proposal, wrong)))
    assert sql("SELECT filename FROM council_submission_documents") == ("right.txt",)
    assert len(stored() - before) == 1
    assert [a[1] for a in audits("council_submission.document_removed")] == ["council_submission.document_removed"]
    accept(admin_client, proposal)
    assert member.delete(file_url(proposal, right)).status_code == 400


@pytest.mark.parametrize("decision, word", [("approve", "approved"), ("decline", "not added")])
def test_staff_hear_about_a_late_file_and_the_member_about_the_decision(admin_client, member, proposal, monkeypatch, decision, word):
    ok(admin_client.put("/api/integrations/notifications/agendas", json={"rules": {"agendas_council_submission": {"extra_emails": "desk@example.com"}}}))
    accept(admin_client, proposal)
    mail = outgoing_mail(monkeypatch)
    late = ok(attach(member, proposal), 201)["id"]
    (told,) = mail
    assert "desk@example.com" in told["to"] and "map.txt" in told["body"]
    bell = ok(admin_client.get("/api/notifications/pending"))["items"]
    assert [(i["title"], i["route"]) for i in bell if i["badge"] == "Proposal File"] == [("Crosswalk", "#agendas/queue")]

    ok(admin_client.post(f"{file_url(proposal, late)}/{decision}"))
    assert address_of(member) in mail[-1]["to"] and "map.txt" in mail[-1]["body"] and word in mail[-1]["body"]
    bell = ok(admin_client.get("/api/notifications/pending"))["items"]
    assert not [i for i in bell if i["badge"] == "Proposal File"]


@pytest.mark.parametrize("said, told", [({"review_note": " Too blurry to read. "}, "Too blurry to read."), ({}, ""), (None, "")])
def test_the_member_reads_why_a_late_file_was_declined(admin_client, member, proposal, monkeypatch, said, told):
    accept(admin_client, proposal)
    late = ok(attach(member, proposal), 201)["id"]
    mail = outgoing_mail(monkeypatch)
    ok(admin_client.post(f"{file_url(proposal, late)}/decline", json=said))
    [document] = ok(member.get(URL))[0]["documents"]
    assert (document["approval_status"], document["review_note"]) == ("declined", told)
    assert (f"Reason: {told}" if told else "Ask the clerk") in mail[-1]["body"]
    assert ("Reason:" in mail[-1]["body"]) == bool(told)


def test_a_reason_for_a_late_file_has_a_limit(admin_client, member, proposal):
    accept(admin_client, proposal)
    late = ok(attach(member, proposal), 201)["id"]
    assert admin_client.post(f"{file_url(proposal, late)}/decline", json={"review_note": "x" * 1001}).status_code == 422
    assert sql("SELECT approval_status FROM council_submission_documents") == ("pending",)


def test_a_proposal_whose_item_was_removed_says_so_and_takes_no_files(admin_client, member, proposal):
    agenda = accept(admin_client, proposal)
    ok(attach(member, proposal), 201)
    assert ok(member.get(URL))[0]["item_removed"] is False
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"))
    assert ok(member.get(URL))[0]["item_removed"] is True
    for client in (member, admin_client):
        refused = attach(client, proposal)
        assert refused.status_code == 400 and "was removed" in refused.json()["detail"]


def test_deleting_a_proposal_keeps_the_files_of_the_others(member, proposal):
    before = stored()
    other = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    ok(attach(member, proposal, "gone.txt"), 201)
    kept = ok(attach(member, other, "bench.txt", b"Bench"), 201)["id"]
    ok(agree(member, "DELETE", f"{URL}/{proposal}"))
    assert member.get(f"{file_url(other, kept)}/download").content == b"Bench"
    assert len(stored() - before) == 1
