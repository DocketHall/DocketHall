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

"""Setting a permit to waived, a line beside a quoted fee, and a prerequisite that is finished."""

import pytest

from tests.features.permits.test_waived_and_paid_fees import _add, _permit
from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status
from tests.support.questions import agree, question as asked


def ledger(pid) -> list[tuple]:
    from app.db import pool

    with pool.connection() as conn:
        return [tuple(r) for r in conn.execute(
            "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s ORDER BY id", (pid,)).fetchall()]


def shown(admin, pid) -> tuple:
    permit = ok(admin.get(f"/api/permits/{pid}"))
    return permit["payment_status"], permit["payment_text"], permit["fee_summary"]["balance_due_cents"]


def waive(admin, pid, **more):
    return ok(agree(admin, "PATCH", f"/api/permits/{pid}", json={"payment_status": "waived", **more}))


def test_a_waived_permit_owes_nothing_anywhere(admin_client):
    pid = _permit(admin_client)
    waive(admin_client, pid)
    assert ledger(pid) == [("fee", 10000, "unpaid"), ("waiver", 10000, "waived")]
    assert shown(admin_client, pid) == ("waived", "Waived", 0)
    _add(admin_client, pid, "escrow_deposit", 5)  # adds the ledger up again
    assert shown(admin_client, pid)[0::2] == ("waived", 0)
    set_status({"id": pid}, "issued")
    ok(admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"}))  # with nothing owed, nothing is asked


def test_waiving_and_approving_together_asks_the_applicant_for_no_money(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$75.00")
    mail_settings()
    sql("UPDATE users SET email_verified = TRUE")
    done = waive(admin_client, permit["id"], status="approved")
    assert done["status"] == "approved"
    [body] = [body for _, subject, body in waiting_mail() if permit["permit_number"] in subject and "Approved" in subject]
    assert "Amount due" not in body and "The city waived $75.00 of the fees." in body
    assert not [subject for _, subject, _ in waiting_mail() if "Fee Waived" in subject]  # one email says it all


def test_only_what_is_still_owed_is_waived(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "payment", 40)
    question = asked(admin_client.patch(f"/api/permits/{pid}", json={"payment_status": "waived"}))
    assert question["because"][0] == "$60.00 will no longer be owed."
    waive(admin_client, pid)
    assert ledger(pid)[-1] == ("waiver", 6000, "waived")
    assert shown(admin_client, pid) == ("paid", "Paid", 0)


def test_a_new_fee_waived_in_the_same_save_is_waived_whole(admin_client):
    pid = _permit(admin_client)
    waive(admin_client, pid, fee_amount="$150.00")
    assert ledger(pid)[-1] == ("waiver", 15000, "waived")
    assert shown(admin_client, pid) == ("waived", "Waived", 0)


def test_a_permit_with_no_fee_can_be_waived(admin_client, applicant_client):
    other = make_permit(admin_client, applicant_client, fee="")
    permit = make_permit(admin_client, applicant_client, fee="")
    _add(admin_client, other["id"], "escrow_deposit", 5)  # on the ledger, but no fee
    mail_settings()
    sql("UPDATE users SET email_verified = TRUE")
    sql("DELETE FROM core_outbox")
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"payment_status": "waived"}))  # no money, so no question
    assert (ledger(permit["id"]), shown(admin_client, permit["id"])) == ([], ("waived", "Waived", 0))
    assert shown(admin_client, other["id"])[0] == "unpaid"
    assert waiting_mail() == []  # nobody is told of $0.00
    ok(agree(admin_client, "PATCH", f"/api/permits/{other['id']}", json={"payment_status": "waived", "status": "approved"}))
    assert shown(admin_client, other["id"])[0] == "waived"
    assert [body for *_, body in waiting_mail() if "waived" in body] == []


@pytest.mark.parametrize(("settle", "says"), [
    (lambda admin, pid: waive(admin, pid), "Remove the waiver under Fees & Escrow to charge the fee again."),
    (lambda admin, pid: _add(admin, pid, "payment", 100), "Record a refund under Fees & Escrow to charge the fee again."),
])
def test_a_settled_permit_is_not_unpaid_by_choosing_the_word(admin_client, settle, says):
    pid = _permit(admin_client)
    settle(admin_client, pid)
    before = shown(admin_client, pid)
    refused = admin_client.patch(f"/api/permits/{pid}", json={"payment_status": "unpaid"})
    assert refused.status_code == 422 or refused.status_code == 400
    assert says in refused.text
    assert shown(admin_client, pid) == before


def test_a_paid_permit_has_nothing_to_waive(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "payment", 100)
    refused = admin_client.patch(f"/api/permits/{pid}", json={"payment_status": "waived"})
    assert "Nothing is owed" in refused.text
    assert shown(admin_client, pid) == ("paid", "Paid", 0)


def test_a_line_beside_a_quoted_fee_asks_with_the_amounts(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$75.00")
    url = f"/api/permits/{permit['id']}/fees"
    line = {"entry_type": "fee", "amount_dollars": 50, "description": "Reinspection"}
    question = asked(admin_client.post(url, json=line))
    assert question["title"] == f"Add “Reinspection” to permit {permit['permit_number']}?"
    assert question["because"] == [
        "The quoted fee of $75.00 is not on the ledger. The first line there takes its place.",
        "With this line of $50.00, the fees come to $50.00.",
        "To charge both, answer no, add a line for the quoted fee, and then this one.",
    ]
    assert ledger(permit["id"]) == []
    ok(agree(admin_client, "POST", url, json=line), 201)
    ok(admin_client.post(url, json={**line, "amount_dollars": 20}), 201)  # the ledger has the fee now
    assert shown(admin_client, permit["id"])[2] == 7000


def test_a_calculation_names_the_quoted_fee_that_it_replaces(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$75.00")
    question = asked(admin_client.post(f"/api/permits/{permit['id']}/fees/calculate", json={
        "square_feet": 1000, "rate_per_sqft": 0.5, "plan_review_pct": 0, "add_to_ledger": True}))
    assert (question["title"], question["because"][0]) == (
        "Replace 1 fee with the new calculation?", "Assessed permit fee: $75.00")


@pytest.mark.parametrize(("status", "met"), [("approved", True), ("issued", True), ("closed", True), ("withdrawn", False), ("under_review", False)])
def test_a_prerequisite_that_was_granted_is_met(admin_client, applicant_client, status, met):
    first = make_permit(admin_client, applicant_client)
    second = make_permit(admin_client, applicant_client, prerequisite_permit_id=first["id"])
    set_status(first, status)
    assert (ok(admin_client.get(f"/api/permits/{second['id']}"))["unmet_prerequisites"] == []) == met


def test_the_applicant_hears_of_this_waiver_only(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, fee="$75.00")
    mail_settings()
    sql("UPDATE users SET email_verified = TRUE")
    _add(admin_client, permit["id"], "waiver", 20)
    sql("DELETE FROM core_outbox")
    done = waive(admin_client, permit["id"])
    [(address, subject, body)] = waiting_mail()
    assert subject.endswith("Fee Waived") and "The city waived $55.00 of the fees" in body and "Balance due now: $0.00" in body
    assert done["told"] == f"{address} was emailed."
    sql("DELETE FROM core_outbox")
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"payment_status": "waived", "review_notes": "Seen"}))
    assert waiting_mail() == []


@pytest.mark.parametrize(("chosen", "after"), [({}, "issued"), ({"status": "under_review"}, "under_review"), ({"status": "submitted"}, "issued")])
def test_waiving_the_rest_issues_the_permit_unless_staff_choose_its_status(admin_client, chosen, after):
    _permit(admin_client)  # of a type that waits for a decision
    pid = _permit(admin_client)
    sql("UPDATE permit_types SET auto_issue_on_payment = TRUE, workflow_template = '[]'::jsonb "
        "WHERE id = (SELECT permit_type_id FROM permits WHERE id = %s)", pid)
    sql("DELETE FROM permit_workflow_steps")
    sql("UPDATE permits SET status = 'submitted' WHERE id = %s", pid)
    _add(admin_client, pid, "payment", 40)
    waive(admin_client, pid, **chosen)
    permit = ok(admin_client.get(f"/api/permits/{pid}"))
    assert permit["status"] == after
    assert any("Issue" in entry["action"] for entry in permit["activity_log"]) == (after == "issued")  # not even for a moment


def test_no_more_escrow_is_released_than_was_deposited(admin_client):
    pid = _permit(admin_client)
    _add(admin_client, pid, "escrow_deposit", 5)
    refused = agree(admin_client, "POST", f"/api/permits/{pid}/fees",
                    json={"entry_type": "escrow_refund", "amount_dollars": 6, "description": "Back"})
    assert (refused.status_code, refused.json()["detail"]) == (400, "Escrow releases would be $1.00 more than was deposited.")
