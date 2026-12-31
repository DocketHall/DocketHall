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
    done = ok(change(admin_client, left, "approved"))
    assert [(s["status"], bool(s["completed_at"])) for s in done["workflow_steps"]] == [("approved", True)]  # nobody waits for it
    set_steps(assigned, "in_progress", name=default, assigned_to="pat")
    assert change(admin_client, assigned, "approved").status_code == 409


def test_issuing_ends_the_steps_that_were_still_open(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    set_steps(permit, "approved", "pending", "in_progress", "revisions_required", assigned_to="pat")
    set_steps(other, "pending")
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "approved"}, reason="Agreed by phone"))
    kept = ok(admin_client.get(f"/api/permits/{permit['id']}"))["workflow_steps"]
    assert [s["status"] for s in kept] == ["approved", "pending", "in_progress", "revisions_required"]
    issued = ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "issued"}, reason="Agreed by phone"))
    assert [s["status"] for s in issued["workflow_steps"]] == ["approved", "na", "na", "na"]
    assert [s["status"] for s in ok(admin_client.get(f"/api/permits/{other['id']}"))["workflow_steps"]] == ["pending"]
    # A step added to an issued permit is new work. Saving the notes does not end it.
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Site visit", "status": "pending"}), 201)
    saved = ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued", "review_notes": "Call first"}))
    assert saved["workflow_steps"][-1]["status"] == "pending"


def test_finishing_a_step_starts_only_the_next_one_of_that_permit(admin_client, applicant_client):
    other, permit, later = (make_permit(admin_client, applicant_client) for _ in range(3))
    set_steps(other, "pending")
    set_steps(permit, "pending", "in_progress", "na", "pending", "pending", assigned_to="pat")
    set_steps(later, "pending")
    second = sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s ORDER BY id OFFSET 1", permit["id"])[0]
    done = ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{second}", json={"status": "approved"}))
    assert [s["status"] for s in done["workflow_steps"]] == ["pending", "approved", "na", "in_progress", "pending"]
    for step in sql("SELECT array_agg(id ORDER BY id) FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])[0][3:]:
        ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{step}", json={"status": "approved"}))
    for left in (other, later):  # the last step has no next one
        assert [s["status"] for s in ok(admin_client.get(f"/api/permits/{left['id']}"))["workflow_steps"]] == ["pending"]


def test_a_permit_is_with_everyone_who_has_a_step_in_progress(admin_client, applicant_client):
    from app.db import pool
    from app.modules.permits.review.review_steps import sync_assigned_to_from_workflow

    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    set_steps(other, "in_progress", assigned_to="elsewhere")
    for name, status in (("sam", "in_progress"), ("", "in_progress"), ("lee", "pending"), ("pat", "in_progress"), ("sam", "in_progress")):
        sql("INSERT INTO permit_workflow_steps (permit_id, step_name, assigned_to, status) VALUES (%s, 'Look', %s, %s)", permit["id"], name, status)
    with pool.connection() as conn, conn.transaction():
        sync_assigned_to_from_workflow(conn, permit["id"])
    assert sql("SELECT assigned_to FROM permits WHERE id = %s", permit["id"]) == ("sam, pat",)
    assert sql("SELECT assigned_to FROM permits WHERE id = %s", other["id"]) == ("",)


def test_a_step_keeps_the_day_it_was_finished_until_it_is_opened_again(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    set_steps(permit, "pending")
    url = f"/api/permits/{permit['id']}/workflow/{sql('SELECT id FROM permit_workflow_steps WHERE permit_id = %s', permit['id'])[0]}"

    def finished(**body):
        return ok(admin_client.patch(url, json=body))["workflow_steps"][0]["completed_at"]

    for done in ("approved", "na"):
        first = finished(status=done)
        assert first and finished(notes=f"Seen, {done}") == first and finished(status=done) == first
        for again in ("pending", "in_progress", "revisions_required"):
            assert finished(status=again) is None
            assert finished(status=done)


def test_a_step_is_changed_only_on_its_own_permit_and_the_log_says_what_changed(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    set_steps(permit, "pending", "in_progress")
    first, second = sql("SELECT array_agg(id ORDER BY id) FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])[0]
    sql("UPDATE permit_workflow_steps SET notes = 'Call first' WHERE id = %s", first)
    assert admin_client.patch(f"/api/permits/{other['id']}/workflow/{second}", json={"status": "na"}).status_code == 404
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{second}", json={"status": "in_progress"}))  # as it was
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{second}", json={"status": "approved"}))
    said = "SELECT array_agg(summary) FROM core_audit_log WHERE action = 'permits.workflow_step_updated'"
    assert sql(said) == (["Fire Marshal -> approved"],)


def test_a_type_without_usable_steps_gets_the_default_step(api_app):
    from app.modules.permits.schema import DEFAULT_WORKFLOW_TEMPLATE
    from app.modules.permits.review.workflow import effective_workflow_template

    unusable = ["Look", None, {"step_name": " "}, {"department": "Zoning"}]
    assert effective_workflow_template(unusable) == DEFAULT_WORKFLOW_TEMPLATE
    assert effective_workflow_template([*unusable, {"step_name": " Look "}]) == [{"step_name": "Look", "department": "", "assigned_to": ""}]


def test_approving_finishes_only_the_default_step(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    for each in (permit, other):
        set_steps(each, "in_progress", assigned_to="pat")
        set_steps_more = "INSERT INTO permit_workflow_steps (permit_id, step_name, department, status) VALUES (%s, 'Staff Review & Approval', 'Permits', %s)"
        sql(set_steps_more, each["id"], "na")
        sql(set_steps_more, each["id"], "pending")
    done = ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "approved"}, reason="Agreed by phone"))
    assert [s["status"] for s in done["workflow_steps"]] == ["in_progress", "na", "approved"]
    assert [s["status"] for s in ok(admin_client.get(f"/api/permits/{other['id']}"))["workflow_steps"]] == ["in_progress", "na", "pending"]
