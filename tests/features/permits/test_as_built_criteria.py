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

"""What staff and applicants are told comes next: everything in the way at once, and where it is settled."""
"""An as-built drawing is asked for always, or only for a project that meets one of the city's criteria."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status
from tests.support.questions import agree, question

URL = "/api/permits"
NEAR, DEEP = "Within 10 feet of a setback", "New foundation"
UNDECIDED = "It is not decided whether the project needs an as-built drawing."


@pytest.fixture
def permit(admin_client, applicant_client):
    made = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", made["id"])
    sql("UPDATE permits SET payment_status = 'waived' WHERE id = %s", made["id"])
    return made


def category(admin, permit, **values):
    return ok(admin.patch(f"{URL}/admin/types/{permit['permit_type_id']}", json=values))


def criteria(admin, permit, *names):
    return category(admin, permit, requires_as_built=True, as_built_criteria=list(names))


def decide(admin, permit, *met):
    return admin.put(f"{URL}/{permit['id']}/as-built/criteria", json={"met": list(met)})


def read(client, permit):
    return ok(client.get(f"{URL}/{permit['id']}"))


def need(client, permit):
    now = read(client, permit)
    return now["requires_as_built"], now["as_built_undecided"], now["as_built_status"]


def move(admin, permit, status):
    return admin.patch(f"{URL}/{permit['id']}", json={"status": status})


def test_a_category_without_criteria_always_asks_for_the_drawing(admin_client, permit):
    assert category(admin_client, permit, requires_as_built=True)["as_built_criteria"] == []
    assert need(admin_client, permit) == (True, False, "not_required")
    set_status(permit, "approved")
    issued = ok(move(admin_client, permit, "issued"))
    assert (issued["as_built_status"], issued["as_built_criteria"]) == ("pending_submission", [])
    refused = agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "closed"}, reason="Done")
    assert (refused.status_code, refused.json()["detail"]) == (400, "Waiting on approved As-Built drawing.")
    assert decide(admin_client, permit).status_code == 409


def test_a_category_that_asks_for_none_ignores_old_criteria(admin_client, permit):
    criteria(admin_client, permit, NEAR)
    category(admin_client, permit, requires_as_built=False)
    assert need(admin_client, permit) == (False, False, "not_required")
    assert read(admin_client, permit)["as_built_criteria"] == []


def test_the_permit_waits_for_the_decision(admin_client, permit):
    criteria(admin_client, permit, NEAR, DEEP)
    set_status(permit, "approved")
    assert need(admin_client, permit) == (False, True, "not_required")
    assert question(move(admin_client, permit, "issued"))["because"] == [UNDECIDED]
    left = ok(admin_client.get(f"{URL}/{permit['id']}/next"))["left"]
    assert left == [{"text": UNDECIDED, "tab": "approvals"}]


def test_a_project_that_meets_one_needs_the_drawing(admin_client, applicant_client, permit):
    criteria(admin_client, permit, NEAR, DEEP)
    set_status(permit, "approved")
    saved = ok(decide(admin_client, permit, DEEP))
    assert (saved["as_built_criteria_met"], saved["as_built_status"]) == ([DEEP], "not_required")
    assert ok(move(admin_client, permit, "issued"))["as_built_status"] == "pending_submission"
    assert "as-built drawing" in read(applicant_client, permit)["what_next"]
    assert "As-Built" in agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "closed"}, reason="Done").json()["detail"]


def test_a_project_that_meets_none_needs_no_drawing(admin_client, permit):
    criteria(admin_client, permit, NEAR)
    set_status(permit, "approved")
    ok(decide(admin_client, permit))
    assert ok(move(admin_client, permit, "issued"))["as_built_status"] == "not_required"
    assert need(admin_client, permit) == (False, False, "not_required")
    assert ok(agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "closed"}, reason="Done"))["status"] == "closed"


def test_issued_without_a_decision_it_waits_for_one_before_closing(admin_client, permit):
    criteria(admin_client, permit, NEAR)
    set_status(permit, "approved")
    issued = ok(agree(admin_client, "PATCH", f"{URL}/{permit['id']}", json={"status": "issued"}, reason="In a hurry"))
    assert issued["as_built_status"] == "not_required"
    assert UNDECIDED in question(move(admin_client, permit, "closed"))["because"]
    assert ok(decide(admin_client, permit, NEAR))["as_built_status"] == "pending_submission"
    assert ok(decide(admin_client, permit))["as_built_status"] == "not_required"


def test_a_drawing_asked_for_before_there_were_criteria_is_still_needed(admin_client, permit):
    set_status(permit, "issued")
    sql("UPDATE permits SET as_built_status = 'pending_submission' WHERE id = %s", permit["id"])
    criteria(admin_client, permit, NEAR)
    assert need(admin_client, permit) == (True, False, "pending_submission")


def test_an_approved_drawing_stays_approved(admin_client, permit):
    criteria(admin_client, permit, NEAR, DEEP)
    set_status(permit, "issued")
    sql("UPDATE permits SET as_built_status = 'approved' WHERE id = %s", permit["id"])
    assert decide(admin_client, permit).status_code == 409
    assert ok(decide(admin_client, permit, NEAR))["as_built_status"] == "approved"


def test_a_decision_outlives_a_change_of_the_criteria(admin_client, permit):
    criteria(admin_client, permit, NEAR, DEEP)
    ok(decide(admin_client, permit, NEAR))
    criteria(admin_client, permit, DEEP)
    assert need(admin_client, permit)[0] is True
    assert ok(decide(admin_client, permit, NEAR, DEEP))["as_built_criteria_met"] == [DEEP, NEAR]
    assert decide(admin_client, permit, "Made up").status_code == 409


@pytest.mark.parametrize("status", ["draft", "closed", "denied"])
def test_nothing_is_decided_on_a_permit_that_is_not_open(admin_client, permit, status):
    criteria(admin_client, permit, NEAR)
    set_status(permit, status)
    assert decide(admin_client, permit, NEAR).status_code == 409


def test_a_decision_is_about_one_permit_and_in_both_logs(admin_client, applicant_client, permit):
    other = ok(applicant_client.post(URL, json={
        "permit_type_id": permit["permit_type_id"], "permit_use_id": permit["permit_use_id"], "applicant_name": "Alex Applicant",
        "property_address": "7 Other St", "accepted_terms": True,
    }), 201)
    criteria(admin_client, permit, NEAR)
    ok(decide(admin_client, permit, NEAR))
    ok(decide(admin_client, permit))
    assert need(admin_client, other) == (False, True, "not_required")
    notes = [entry["note"] for entry in read(admin_client, permit)["activity_log"] if entry["action"] == "As-Built Decision"]
    assert notes == [f"Needed: {NEAR}", "Not needed: the project meets none of the criteria"]
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'permits.as_built_decided'")[0] == 2
    assert decide(applicant_client, permit, NEAR).status_code == 403
    assert decide(admin_client, {"id": 999999}, NEAR).status_code == 404


def test_the_city_lists_each_criterion_once(admin_client, permit):
    saved = criteria(admin_client, permit, f" {NEAR} ", "", DEEP, DEEP.upper())
    assert saved["as_built_criteria"] == [NEAR, DEEP]
    assert category(admin_client, permit, description="Decks")["as_built_criteria"] == [NEAR, DEEP]
    assert category(admin_client, permit, as_built_criteria=[])["as_built_criteria"] == []
    made = ok(admin_client.post(f"{URL}/admin/types", json={"name": "Walls", "requires_as_built": True, "as_built_criteria": [DEEP]}), 201)
    assert made["as_built_criteria"] == [DEEP]
