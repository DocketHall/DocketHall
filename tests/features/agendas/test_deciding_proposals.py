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


"""Agenda items proposed by council members: each is decided once, and nothing reaches a finalized agenda."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.complaints import during, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import stored

URL = "/api/agendas/council/submissions"


@pytest.fixture()
def member(api_app):
    return staff(api_app, "agendas.submit", role="council_member")


@pytest.fixture()
def proposal(member):
    return ok(member.post(URL, json={"title": "Crosswalk"}), 201)["id"]


def attach(client, proposal):
    return client.post(f"{URL}/{proposal}/documents", files={"file": ("map.txt", b"Map", "text/plain")})


def accept(client, proposal, agenda):
    return client.post(f"{URL}/{proposal}/accept", json={"agenda_id": agenda["id"]})


def decline(client, proposal, agenda=None):
    return client.post(f"{URL}/{proposal}/decline", json={"review_note": "No"})


@pytest.mark.parametrize("first", [accept, decline])
@pytest.mark.parametrize("second", [accept, decline])
def test_a_proposal_is_decided_once(admin_client, proposal, first, second):
    agenda = make_agenda(admin_client)
    decided = ok(first(admin_client, proposal, agenda))["status"]
    assert second(admin_client, proposal, agenda).status_code == 400
    assert sql("SELECT status FROM council_submissions") == (decided,)


def test_a_file_removed_while_it_is_copied_leaves_no_copy(admin_client, member, proposal, monkeypatch):
    from app.modules.agendas import submission_review

    _, removed = (ok(attach(member, proposal), 201)["id"] for _ in range(2))
    before, copy = stored(), submission_review.copy_submission_doc_object

    def copy_then_remove(*args):
        copied = copy(*args)
        sql("DELETE FROM council_submission_documents WHERE id = %s", removed)
        return copied

    monkeypatch.setattr(submission_review, "copy_submission_doc_object", copy_then_remove)
    ok(accept(admin_client, proposal, make_agenda(admin_client)))
    assert stored() - before == {sql("SELECT object_key FROM agenda_documents")[0]}


def test_the_proposal_that_was_accepted_is_the_one_on_the_agenda(admin_client, member, proposal):
    another = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    agenda = make_agenda(admin_client)
    ok(accept(admin_client, another, agenda))
    assert [item["title"] for item in get_agenda(admin_client, agenda["id"])["items"]] == ["Bench"]
    assert {p["title"]: p["status"] for p in ok(member.get(URL))} == {"Crosswalk": "pending", "Bench": "accepted"}


ACTIONS = {
    "accept": lambda admin, member, url, agenda: admin.post(f"{url}/accept", json={"agenda_id": agenda["id"]}),
    "decline": lambda admin, member, url, agenda: admin.post(f"{url}/decline", json={"review_note": "No"}),
    "edit": lambda admin, member, url, agenda: member.patch(url, json={"title": "Other"}),
    "delete": lambda admin, member, url, agenda: agree(member, "DELETE", url),
}


@pytest.mark.parametrize("action", ACTIONS)
def test_a_proposal_decided_at_the_same_moment_is_left_alone(admin_client, member, proposal, action):
    agenda = make_agenda(admin_client)
    decide = "UPDATE council_submissions SET status = 'declined', review_note = 'First' WHERE id = %s"
    res, = during(decide, (proposal,), lambda: ACTIONS[action](admin_client, member, f"{URL}/{proposal}", agenda))
    assert res.status_code == 400
    assert sql("SELECT title, status, review_note FROM council_submissions") == ("Crosswalk", "declined", "First")
    assert get_agenda(admin_client, agenda["id"])["items"] == []


@pytest.mark.parametrize("action", ["approve", "decline"])
def test_a_late_file_decided_at_the_same_moment_is_left_alone(admin_client, member, proposal, action):
    agenda = make_agenda(admin_client)
    ok(accept(admin_client, proposal, agenda))
    late = ok(attach(member, proposal), 201)["id"]
    other = "declined" if action == "approve" else "approved"
    decide = "UPDATE council_submission_documents SET approval_status = %s WHERE id = %s"
    res, = during(decide, (other, late), lambda: admin_client.post(f"{URL}/{proposal}/documents/{late}/{action}"))
    assert res.status_code == 400
    assert sql("SELECT approval_status FROM council_submission_documents") == (other,)
    assert get_agenda(admin_client, agenda["id"])["items"][0]["documents"] == []


def test_nothing_is_added_to_a_finalized_agenda(admin_client, member, proposal):
    agenda = make_agenda(admin_client)
    ok(accept(admin_client, proposal, agenda))
    late = ok(attach(member, proposal), 201)["id"]
    another = ok(member.post(URL, json={"title": "Bench"}), 201)["id"]
    finalize(admin_client, agenda["id"])
    assert attach(admin_client, proposal).status_code == 400
    assert admin_client.post(f"{URL}/{proposal}/documents/{late}/approve").status_code == 400
    assert accept(admin_client, another, agenda).status_code == 400
    (item,) = get_agenda(admin_client, agenda["id"])["items"]
    assert (item["title"], item["documents"]) == ("Crosswalk", [])


def test_a_clerks_own_proposals_are_only_their_own(admin_client, member, proposal):
    own = ok(admin_client.post("/api/agendas/council/submissions", json={"title": "Clerk's own"}), 201)["id"]
    listed = lambda client, query="": sorted(p["id"] for p in ok(client.get(f"/api/agendas/council/submissions{query}")))  # noqa: E731
    everybodys = listed(admin_client)
    assert own in everybodys and len(everybodys) == 2
    assert listed(admin_client, "?mine=true") == listed(admin_client, "?mine=true&limit=1") == [own]
    assert len(listed(admin_client, "?limit=1")) == 1
    assert listed(member) == listed(member, "?mine=true") == [n for n in everybodys if n != own]


@pytest.mark.parametrize("sent", [{}, {"review_note": "  "}])
def test_a_proposal_is_declined_only_with_a_reason(admin_client, proposal, sent):
    refused = admin_client.post(f"{URL}/{proposal}/decline", json=sent)
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"][-1] == "review_note"
    assert sql("SELECT status FROM council_submissions") == ("pending",)
    ok(admin_client.post(f"{URL}/{proposal}/decline", json={"review_note": " No money "}))
    assert sql("SELECT status, review_note FROM council_submissions") == ("declined", "No money")
    # A proposal that is not there is not found, whatever was sent.
    assert admin_client.post(f"{URL}/{proposal + 999}/decline", json=sent).status_code == 404
