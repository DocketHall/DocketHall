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

import pytest

from tests.support.mail import collect
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import attach, set_status
from tests.support.questions import agree, question


def left(admin, permit):
    found = ok(admin.get(f"/api/permits/{permit['id']}/next"))
    return found["target"], [(item["text"].split(":")[0].rstrip("."), item["tab"]) for item in found["left"]]


def needs_plans(permit):
    use = sql("INSERT INTO permit_uses (permit_type_id, name, requires_plans) SELECT permit_type_id, %s, TRUE FROM permits WHERE id = %s RETURNING id",
              f"Use {uid()}", permit["id"])[0]
    sql("UPDATE permits SET permit_use_id = %s WHERE id = %s RETURNING id", use, permit["id"])


def a_step(permit, name, status="in_progress"):
    sql("INSERT INTO permit_workflow_steps (permit_id, step_name, assigned_to, status) VALUES (%s, %s, 'pat', %s) RETURNING id", permit["id"], name, status)


def a_visit(permit, kind, result, day="2026-01-05"):
    sql("INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date, result) VALUES (%s, %s, %s, %s) RETURNING id", permit["id"], kind, day, result)


@pytest.fixture
def permit(admin_client, applicant_client):
    made = make_permit(admin_client, applicant_client)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", made["id"])
    return made


def test_everything_before_approval_is_listed_at_once(admin_client, applicant_client, permit):
    needs_plans(permit)
    a_step(permit, "Zoning")
    a_step(permit, "Fire", "pending")
    assert left(admin_client, permit) == ("approved", [("Required documents are missing", "documents"), ("Review is not finished", "workflow")])
    # The same as the server asks about when somebody goes past it.
    asked = question(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "approved"}))
    assert asked["because"][:2] == [item["text"] for item in ok(admin_client.get(f"/api/permits/{permit['id']}/next"))["left"]]
    attach(applicant_client, permit, category="Plans")
    assert left(admin_client, permit) == ("approved", [("Review is not finished", "workflow")])


def test_the_last_step_is_not_in_the_way_of_the_approval_that_finishes_it(admin_client, permit):
    a_step(permit, "Fire", "approved")
    a_step(permit, "Zoning")
    assert left(admin_client, permit) == ("approved", [])


def test_two_open_steps_are_in_the_way_whatever_is_finished(admin_client, permit):
    a_step(permit, "Fire", "approved")
    a_step(permit, "Zoning")
    a_step(permit, "Planning", "pending")
    assert left(admin_client, permit) == ("approved", [("Review is not finished", "workflow")])


def test_a_step_still_open_is_in_the_way_of_issuing(admin_client, permit):
    a_step(permit, "Zoning")
    set_status(permit, "approved")
    target, found = left(admin_client, permit)
    assert target == "issued" and ("Review is not finished", "workflow") in found


def test_an_issued_permit_lists_what_is_left_before_it_is_closed(admin_client, permit):
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = (SELECT permit_type_id FROM permits WHERE id = %s) RETURNING id", permit["id"])
    set_status(permit, "issued")
    a_visit(permit, "Framing", "failed")
    target, found = left(admin_client, permit)
    tabs = [tab for _, tab in found]
    assert target == "closed" and tabs == ["fees", "inspections", "inspections", "documents"], found
    refused = agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "closed"}, reason="All done")
    assert (refused.status_code, refused.json()["detail"]) == (400, "Waiting on approved As-Built drawing.")


@pytest.mark.parametrize("status", ["denied", "closed", "withdrawn", "revoked", "draft"])
def test_nothing_comes_after_a_finished_permit(admin_client, permit, status):
    set_status(permit, status)
    assert left(admin_client, permit) == ("", [])


def test_a_license_is_not_closed_when_the_work_is_done(admin_client, permit):
    set_status(permit, "issued")
    sql("UPDATE permits SET permit_kind = 'annual_license' WHERE id = %s RETURNING id", permit["id"])
    assert left(admin_client, permit) == ("", [])


def test_staff_read_whether_the_applicant_is_emailed(admin_client, permit, monkeypatch):
    def told():
        return ok(admin_client.get(f"/api/permits/{permit['id']}/next"))["told"]

    collect(monkeypatch)
    sql("UPDATE permits SET applicant_email = 'pat@example.com', applicant_email_set_by = 'admin' WHERE id = %s RETURNING id", permit["id"])
    assert told() == "pat@example.com is emailed when you go on."
    # Typed by the applicant, whose own address is not confirmed.
    sql("UPDATE permits SET applicant_email_set_by = '' WHERE id = %s RETURNING id", permit["id"])
    sql("UPDATE users SET email_verified = FALSE WHERE id = (SELECT applicant_user_id FROM permits WHERE id = %s) RETURNING id", permit["id"])
    assert told() == "No email address was given or confirmed, so tell them yourself."


def test_only_staff_are_told_what_is_left(anon_client, applicant_client, permit):
    assert applicant_client.get(f"/api/permits/{permit['id']}/next").status_code == 403
    assert anon_client.get(f"/api/permits/{permit['id']}/next").status_code == 401


# ------------------------------------------------------------------ the applicant


def told(client, permit):
    return ok(client.get(f"/api/permits/{permit['id']}"))["what_next"]


def test_an_applicant_reads_what_to_do_about_each_status(admin_client, applicant_client, permit):
    assert told(applicant_client, permit) == "You do not need to do anything now. We will email you when its status changes."
    set_status(permit, "needs_info")
    assert "correct it" in told(applicant_client, permit)
    set_status(permit, "approved")
    assert told(applicant_client, permit) == "Pay the $100.00 that is due. The city then issues your permit."
    set_status(permit, "denied")
    assert told(applicant_client, permit) == "Contact City Hall if you have questions."


def test_an_applicant_pays_the_fee_and_the_escrow_together(applicant_client, permit):
    set_status(permit, "approved")
    sql("UPDATE permits SET escrow_required_cents = 5000 WHERE id = %s RETURNING id", permit["id"])
    assert told(applicant_client, permit) == "Pay the $150.00 that is due. The city then issues your permit."


def test_an_applicant_who_owes_nothing_is_not_asked_to_pay(admin_client, applicant_client, permit):
    ok(admin_client.post(f"/api/permits/{permit['id']}/fees", json={"entry_type": "payment", "description": "Paid", "amount_dollars": 100}), 201)
    set_status(permit, "approved")
    assert told(applicant_client, permit) == "The permit is not issued yet. We will email you when it is."


def test_missing_documents_are_named_to_the_applicant(applicant_client, permit):
    needs_plans(permit)
    assert told(applicant_client, permit).startswith("Add these on the Documents tab: ")


def test_the_deadline_is_told_only_once_the_application_is_complete(admin_client, applicant_client, permit):
    from tests.support.days import day

    url = f"/api/permits/{permit['id']}"
    ok(admin_client.patch(url, json={"planning_data": {"decision_days": 60}}))
    assert "The city has until" not in told(applicant_client, permit)
    ok(admin_client.patch(url, json={"planning_data": {"complete_date": day(0)}}))
    assert "The city has until" in told(applicant_client, permit)
    sql("UPDATE permits SET planning_data = planning_data || '{\"complete_date\": \"2020-01-01\"}'::jsonb WHERE id = %s RETURNING id", permit["id"])
    assert "The city has until" not in told(applicant_client, permit)  # it has passed


def test_the_work_after_issue_is_told_in_order(applicant_client, permit):
    set_status(permit, "issued")
    assert told(applicant_client, permit) == "Do the work, and ask for its inspections on the Inspections tab."
    a_visit(permit, "Final", "scheduled")
    assert told(applicant_client, permit).startswith("An inspection is still to be made.")
    a_visit(permit, "Framing", "failed")
    assert told(applicant_client, permit).startswith("An inspection did not pass.")
    a_visit(permit, "Framing", "passed")
    a_visit(permit, "Final", "passed")
    assert told(applicant_client, permit) == "Every inspection has passed. The city closes the permit."


@pytest.mark.parametrize("state", ["pending_submission", "revision_requested"])
def test_an_applicant_is_told_of_the_as_built_drawing(applicant_client, permit, state):
    set_status(permit, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = (SELECT permit_type_id FROM permits WHERE id = %s) RETURNING id", permit["id"])
    sql("UPDATE permits SET as_built_status = %s WHERE id = %s RETURNING id", state, permit["id"])
    assert "as-built drawing" in told(applicant_client, permit)


@pytest.mark.parametrize("state", ["under_review", "approved"])
def test_an_as_built_drawing_that_was_sent_is_not_asked_for_again(applicant_client, permit, state):
    set_status(permit, "issued")
    sql("UPDATE permit_types SET requires_as_built = TRUE WHERE id = (SELECT permit_type_id FROM permits WHERE id = %s) RETURNING id", permit["id"])
    sql("UPDATE permits SET as_built_status = %s WHERE id = %s RETURNING id", state, permit["id"])
    assert "as-built drawing" not in told(applicant_client, permit)


def test_inspections_are_not_mentioned_where_the_city_makes_none(applicant_client, permit):
    set_status(permit, "issued")
    sql("""UPDATE core_modules SET features = features || '{"inspections": false}'::jsonb WHERE module_id = 'permits' RETURNING 1""")
    assert told(applicant_client, permit) == "You can do the work. The city closes the permit when it is done."


def test_a_cancelled_inspection_is_still_to_be_asked_for(applicant_client, permit):
    set_status(permit, "issued")
    a_visit(permit, "Framing", "passed")
    a_visit(permit, "Final", "cancelled")
    assert told(applicant_client, permit) == "Do the work, and ask for its inspections on the Inspections tab."


def test_a_license_holder_has_nothing_to_do(applicant_client, permit):
    set_status(permit, "issued")
    sql("UPDATE permits SET permit_kind = 'annual_license' WHERE id = %s RETURNING id", permit["id"])
    assert told(applicant_client, permit) == "You do not need to do anything now."
