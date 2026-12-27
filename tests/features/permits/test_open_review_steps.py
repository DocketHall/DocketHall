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

"""Open review steps hold approval, issue and automatic issue, except the step every permit gets by default."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree


def set_steps(permit, *statuses, name="Fire Marshal", assigned_to=""):
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    for status in statuses:
        sql("INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) "
            "VALUES (%s, %s, 'Permits', %s, %s)", permit["id"], name, assigned_to, status)


def change(client, permit, status):
    return client.patch(f"/api/permits/{permit['id']}", json={"status": status})


@pytest.mark.parametrize("to", ["approved", "issued"])
@pytest.mark.parametrize(("step", "holds"), [
    ("pending", True), ("in_progress", True), ("revisions_required", True), ("approved", False), ("na", False),
])
def test_an_open_step_holds_the_permit_until_staff_give_a_reason(admin_client, applicant_client, to, step, holds):
    permit = make_permit(admin_client, applicant_client)
    set_steps(permit, "approved", step, assigned_to="pat")
    res = change(admin_client, permit, to)
    assert (res.status_code == 409) == holds, res.text
    if holds:
        assert "Review is not finished: Fire Marshal (pat)." in res.json()["detail"]
        ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": to}, reason="Agreed at the counter"))
        note, = sql("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = %s", permit["id"], f"{to.title()} With Override")
        assert note.startswith("Agreed at the counter (Overrode: Review is not finished")


@pytest.mark.parametrize("to", ["denied", "needs_info"])
def test_open_steps_do_not_hold_other_decisions(admin_client, applicant_client, to):
    permit = make_permit(admin_client, applicant_client)
    set_steps(permit, "pending", assigned_to="pat")
    body = {"status": to, "review_notes": "Send new plans."}
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json=body))


def test_the_default_step_holds_nothing_until_it_is_assigned(admin_client, applicant_client):
    default = "Staff Review & Approval"
    left, assigned = (make_permit(admin_client, applicant_client) for _ in range(2))
    # "Reset to Default" in the catalog saves the default step as the type's own.
    sql("UPDATE permit_types SET workflow_template = %s::jsonb WHERE id = %s",
        '[{"step_name": "Staff Review & Approval", "department": "Permits"}]', left["permit_type_id"])
    set_steps(left, "in_progress", name=default)
    ok(change(admin_client, left, "approved"))
    set_steps(assigned, "in_progress", name=default, assigned_to="pat")
    assert change(admin_client, assigned, "approved").status_code == 409


def test_issuing_ends_the_steps_that_were_still_open(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    set_steps(permit, "approved", "pending", "in_progress", "revisions_required", assigned_to="pat")
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "approved"}, reason="Agreed by phone"))
    kept = ok(admin_client.get(f"/api/permits/{permit['id']}"))["workflow_steps"]
    assert [s["status"] for s in kept] == ["approved", "pending", "in_progress", "revisions_required"]
    issued = ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "issued"}, reason="Agreed by phone"))
    assert [s["status"] for s in issued["workflow_steps"]] == ["approved", "na", "na", "na"]
    # A step added to an issued permit is new work. Saving the notes does not end it.
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Site visit", "status": "pending"}), 201)
    saved = ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued", "review_notes": "Call first"}))
    assert saved["workflow_steps"][-1]["status"] == "pending"
