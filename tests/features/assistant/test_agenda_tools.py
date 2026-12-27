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


"""Agendas, todos, council proposals and permit steps run through the assistant."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.assistant import ADMIN, agreed, done, plain, refused, sql, staff, while_uncommitted
from tests.support.days import day
from tests.support.payments import make_permit


def titles(client, agenda_id):
    return [i["title"] for i in get_agenda(client, agenda_id)["items"]]


@pytest.fixture()
def permit(admin_client):
    return make_permit(admin_client, admin_client)


@pytest.fixture()
def proposal(admin_client):
    return done("propose_agenda_item", title="Dog park", description="Add one", target_date=day(60))["submission_id"]


def test_a_finalized_agenda_keeps_its_items_and_their_sections(admin_client, permit, proposal):
    agenda = make_agenda(admin_client, "One", "Two")
    first, second = (i["id"] for i in agenda["items"])
    todo = done("create_todo", title="Later")["todo_id"]
    finalize(admin_client, agenda["id"])
    for tool, args in (
        ("add_agenda_item", {"title": "Three"}),
        ("update_agenda_item", {"item_id": first, "section_name": "Consent Agenda"}),
        ("delete_agenda_item", {"item_id": first}),
        ("merge_agenda_items", {"keep_item_id": first, "remove_item_id": second, "title": "Both"}),
        ("push_permit_to_agenda", {"permit_number": permit["permit_number"]}),
        ("assign_todo_to_agenda", {"todo_id": todo}),
        ("decide_council_submission", {"submission_id": proposal, "decision": "accept"}),
    ):
        assert "finalized" in refused(tool, agenda_id=agenda["id"], **args).lower(), tool
    assert titles(admin_client, agenda["id"]) == ["One", "Two"]
    assert sql("SELECT status FROM council_submissions WHERE id = %s", proposal) == [("pending",)]


def test_wording_corrected_in_a_finalized_agenda_marks_it_as_amended(admin_client):
    """As on the screen, which allows the same."""
    agenda = make_agenda(admin_client, "Rode salt")
    finalize(admin_client, agenda["id"])
    done("update_agenda_item", agenda_id=agenda["id"], item_id=agenda["items"][0]["id"], title="Road salt")
    assert titles(admin_client, agenda["id"]) == ["Road salt"]
    assert sql("SELECT amended_at IS NOT NULL FROM agendas WHERE id = %s", agenda["id"]) == [(True,)]


def test_a_draft_agenda_can_be_changed(admin_client, permit, proposal):
    agenda = make_agenda(admin_client, "One", "Two", "Three")
    aid, (first, second, third) = agenda["id"], (i["id"] for i in agenda["items"])
    assert "must be different" in refused("merge_agenda_items", agenda_id=aid, keep_item_id=first, remove_item_id=first, title="x")
    assert "cannot be undone" in refused("merge_agenda_items", agenda_id=aid, keep_item_id=first, remove_item_id=second, title="Both")
    agreed("merge_agenda_items", agenda_id=aid, keep_item_id=first, remove_item_id=second, title="Both", fiscal_impact="$5")
    agreed("delete_agenda_item", agenda_id=aid, item_id=third)
    assert "not found" in refused("delete_agenda_item", agenda_id=aid, item_id=third)
    done("push_permit_to_agenda", agenda_id=aid, permit_number=permit["permit_number"])
    done("decide_council_submission", submission_id=proposal, decision="accept", agenda_id=aid)
    shown = titles(admin_client, aid)
    assert shown[0] == "Both" and permit["permit_number"] in shown[1] and shown[2] == "Dog park"
    assert "not found" in refused("push_permit_to_agenda", agenda_id=aid, permit_number="PRM-0")
    assert sql("SELECT target_id FROM core_audit_log WHERE action = 'agenda.item_deleted'") == [(str(third),)]


def test_archiving_keeps_a_draft_item_private(admin_client):
    agenda = make_agenda(admin_client, "Resolution 5")
    item = {"agenda_id": agenda["id"], "item_id": agenda["items"][0]["id"]}
    assert "draft agenda" in refused("archive_item_to_records", **item, is_public=True)
    assert sql("SELECT count(*) FROM repository_documents WHERE title = 'Resolution 5'") == [(0,)]
    private = done("archive_item_to_records", **item)
    finalize(admin_client, agenda["id"])
    public = agreed("archive_item_to_records", **item, is_public=True)
    assert sql("SELECT doc_number, is_public FROM repository_documents WHERE title = 'Resolution 5' ORDER BY id") == [
        (private["doc_number"], False), (public["doc_number"], True),
    ]
    assert private["doc_number"].endswith(f"-{private['doc_id']:04d}") and private["doc_number"] != public["doc_number"]
    assert "not found" in refused("archive_item_to_records", agenda_id=agenda["id"], item_id=999999)


def test_todos_accept_only_known_statuses(admin_client):
    todo = done("create_todo", title="Order salt")["todo_id"]
    assert "todo_status: Input should be" in refused("update_todo", todo_id=todo, todo_status="archived")
    done("update_todo", todo_id=todo, todo_status="In_Progress", assigned_to="sam", due_date="2027-01-05")
    listed = done("list_backlog_todos", status="in_progress")["todos"]
    assert [(plain(t["title"]), t["assigned_to"], t["target_date"]) for t in listed] == [("Order salt", "sam", "2027-01-05")]
    assert "No fields" in refused("update_todo", todo_id=todo)
    item = make_agenda(admin_client, "On an agenda")["items"][0]["id"]
    assert "not found" in refused("update_todo", todo_id=item, title="Changed")


def test_council_members_see_and_edit_only_their_own_proposals(proposal):
    other = {**staff("agendas.submit"), "id": 999, "username": "other"}
    assert "only edit your own" in refused("update_council_submission", other, submission_id=proposal, title="Mine now")
    assert done("list_council_submissions", other)["submissions"] == []
    assert [s["id"] for s in done("list_council_submissions", staff("agendas.submit"), status="pending")["submissions"]] == [proposal]
    assert refused("update_council_submission", submission_id=proposal, title=" ") == "title: This is required"
    assert "No fields" in refused("update_council_submission", submission_id=proposal)
    done("update_council_submission", submission_id=proposal, target_date="", section="Old Business")
    assert sql("SELECT title, section, target_date FROM council_submissions WHERE id = %s", proposal) == [("Dog park", "Old Business", None)]


def test_a_proposal_being_reviewed_cannot_be_edited_at_the_same_moment(proposal):
    error = while_uncommitted(
        "UPDATE council_submissions SET status = 'accepted' WHERE id = %s", (proposal,),
        lambda: refused("update_council_submission", submission_id=proposal, title="Changed late"),
    )
    assert "Only pending" in error
    assert sql("SELECT title FROM council_submissions WHERE id = %s", proposal) == [("Dog park",)]


@pytest.mark.parametrize("status", ["approved-ish", ""])
def test_permits_accept_only_known_statuses(permit, status):
    refused("update_permit_status", permit_number=permit["permit_number"], status=status)
    assert sql("SELECT status FROM permits WHERE id = %s", permit["id"]) == [(permit["status"],)]


@pytest.mark.parametrize("change", [
    {"amount_dollars": "nan"}, {"amount_dollars": "inf"}, {"amount_dollars": 0}, {"amount_dollars": 1_000_001},
    {"amount_dollars": "ten"}, {"entry_type": "bribe"},
])
def test_permit_fees_need_a_real_amount_and_a_known_type(permit, change):
    before = sql("SELECT count(*) FROM permit_fee_entries")
    args = {"permit_number": permit["permit_number"], "description": "Extra", "amount_dollars": 5, **change}
    error = refused("add_permit_fee", **args)
    assert "amount_dollars" in error or "entry" in error
    assert sql("SELECT count(*) FROM permit_fee_entries") == before
    assert agreed("add_permit_fee", ADMIN, **{**args, "amount_dollars": 5, "entry_type": "fee"})["amount_cents"] == 500


def test_contractor_and_work_order_statuses_are_checked(admin_client):
    done("add_contractor_license", business_name="Bo Builders", license_number="L-1")
    refused("update_contractor_license", license_number="L-1", status="excellent")
    order = done("create_work_order", location="Main", description="Hole")["work_order_number"]
    refused("update_work_order", work_order_number=order, status="vanished")
    refused("update_work_order", work_order_number=order, priority="someday")
    assert sql("SELECT status FROM contractor_licenses WHERE license_number = 'L-1'") == [("active",)]
    assert sql("SELECT status, priority FROM public_works_orders WHERE work_order_number = %s", order) == [("open", "normal")]
