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

"""A finished permit is not open work and takes no new charges, but money owed or taken is still recorded."""

import pytest
from tests.support.questions import agree
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import make_expiring_license, set_status, sign_up

FINISHED = ["denied", "closed", "revoked", "withdrawn", "expired", "cancelled"]
PAYABLE_WHEN_FINISHED = ["denied", "closed", "withdrawn", "expired"]


def entry(client, permit, kind, dollars, **more):
    body = {"entry_type": kind, "description": kind, "amount_dollars": dollars, **more}
    return agree(client, "POST", f"/api/permits/{permit['id']}/fees", json=body)


@pytest.mark.parametrize("status", ["revoked", "cancelled"])
def test_a_revoked_permit_takes_money_but_no_new_charges(admin_client, applicant_client, status):
    permit = make_permit(admin_client, applicant_client)
    fee = ok(entry(admin_client, permit, "fee", 10), 201)["fee_entries"][-1]
    ok(entry(admin_client, permit, "fee", 35), 201)
    set_status(permit, status)
    url = f"/api/permits/{permit['id']}"
    fee_url = f"{url}/fees/{fee['id']}"
    for res in (
        entry(admin_client, permit, "fee", 10),
        entry(admin_client, permit, "escrow_deposit", 10),
        agree(admin_client, "PATCH", fee_url, json={"amount_dollars": 5}),
        admin_client.patch(fee_url, json={"status": "unpaid"}),
        agree(admin_client, "DELETE", fee_url),
        agree(admin_client, "POST", f"{url}/fees/calculate", json={"square_feet": 100, "add_to_ledger": True}),
        admin_client.patch(url, json={"fee_amount": "$999.00"}),
    ):
        assert res.status_code == 409 and status in res.json()["detail"], res.text
    ok(entry(admin_client, permit, "payment", 50), 201)
    ok(entry(admin_client, permit, "refund", 20), 201)
    ok(entry(admin_client, permit, "waiver", 5), 201)
    ok(agree(admin_client, "PATCH", fee_url, json={"status": "waived"}))


@pytest.mark.parametrize("status", PAYABLE_WHEN_FINISHED)
def test_a_late_payment_is_recorded_without_reopening_the_permit(admin_client, applicant_client, status):
    permit = make_permit(admin_client, applicant_client)
    fee = ok(entry(admin_client, permit, "fee", 10), 201)["fee_entries"][-1]
    ok(entry(admin_client, permit, "fee", 15), 201)
    ok(entry(admin_client, permit, "escrow_deposit", 30), 201)
    set_status(permit, status)
    url = f"/api/permits/{permit['id']}"
    fee_url = f"{url}/fees/{fee['id']}"
    for res in (
        entry(admin_client, permit, "fee", 10),
        entry(admin_client, permit, "escrow_deposit", 10),
        agree(admin_client, "PATCH", fee_url, json={"amount_dollars": 5}),
        agree(admin_client, "DELETE", fee_url),
    ):
        assert res.status_code == 409 and status in res.json()["detail"], res.text

    part = ok(entry(admin_client, permit, "payment", 4), 201)
    mine = ok(applicant_client.get("/api/my-account/summary"))["permits"][0]
    left = part["fee_summary"]
    assert mine["fee_summary"]["balance_due_cents"] == left["balance_due_cents"]
    # The city still takes money for a denied or withdrawn permit, but does not ask for it.
    unasked = status in ("denied", "withdrawn")
    assert (left["balance_due_cents"] == 0, left["not_collected_cents"] > 0) == (unasked, unasked)
    ok(admin_client.patch(fee_url, json={"status": "paid", "amount_paid_dollars": 6}))
    ok(entry(admin_client, permit, "escrow_refund", 30), 201)
    ok(entry(admin_client, permit, "waiver", 5), 201)
    ok(agree(admin_client, "PATCH", fee_url, json={"status": "waived"}))
    after = ok(entry(admin_client, permit, "refund", 2), 201)
    assert (after["status"], after["fee_summary"]["escrow_held_cents"]) == (status, 0)
    receipt = applicant_client.get(f"{url}/receipt")
    assert receipt.status_code == 200 and "Payment Receipt" in receipt.headers["content-disposition"]


@pytest.mark.parametrize("status", ["approved", *FINISHED])
def test_a_finished_permit_is_not_counted_or_queued_as_open(admin_client, applicant_client, api_app, status):
    reviewer = sign_up(api_app, "non_admin_staff", "permits.manage")
    name = reviewer.user["username"]
    permit = make_permit(admin_client, applicant_client)
    step = sql("UPDATE permit_workflow_steps SET status = 'in_progress', assigned_to = %s WHERE permit_id = %s RETURNING id",
               name, permit["id"])[0]
    sql("UPDATE permits SET assigned_to = %s WHERE id = %s", name, permit["id"])
    set_status(permit, status)
    is_open = status not in FINISHED

    for queue in ("waiting_on_me", "outstanding_review"):
        exported = reviewer.get(f"/api/permits/export.csv?status={queue}").text
        assert (permit["permit_number"] in exported) == is_open, queue
    bell = ok(reviewer.get("/api/notifications/pending"))["items"]
    assert any(item["key"] == f"permit-step-{step}" for item in bell) == is_open
    assert ok(applicant_client.get("/api/my-account/summary"))["counts"]["open_permits"] == int(is_open)
    assert ok(admin_client.get("/api/permits/reports/summary"))["permits"]["open"] == int(is_open)


@pytest.mark.parametrize(("status", "due"), [("cancelled", True), ("denied", True), ("revoked", False), ("submitted", False)])
def test_a_license_is_still_due_when_its_renewal_never_took_effect(admin_client, applicant_client, status, due):
    permit_id, _ = make_expiring_license(admin_client, applicant_client)
    renewal = ok(agree(applicant_client, "POST", f"/api/permits/{permit_id}/renew"), 201)
    set_status(renewal, status)
    listed = ok(admin_client.get("/api/permits/renewals/upcoming?days=60"))["items"]
    assert any(i["category"] == "business_license" and i["source_id"] == permit_id for i in listed) == due


def test_staff_record_an_application_as_withdrawn(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}"
    ok(admin_client.post(f"{url}/inspections", json={"inspection_type": "Final"}), 201)
    after = ok(agree(admin_client, "PATCH", url, json={"status": "withdrawn"}))
    assert (after["status"], [i["result"] for i in after["inspections"]]) == ("withdrawn", ["cancelled"])
    assert applicant_client.post(f"{url}/messages", json={"body": "Hello"}).status_code == 400


def test_no_more_escrow_is_released_than_was_deposited(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}/fees"
    deposit = ok(entry(admin_client, permit, "escrow_deposit", 30), 201)["fee_entries"][-1]["id"]
    release = ok(entry(admin_client, permit, "escrow_refund", 20), 201)["fee_entries"][-1]["id"]
    for res in (
        entry(admin_client, permit, "escrow_refund", 10.01),
        admin_client.patch(f"{url}/{release}", json={"amount_dollars": 30.01}),
        admin_client.patch(f"{url}/{deposit}", json={"amount_dollars": 19.99}),
        agree(admin_client, "DELETE", f"{url}/{deposit}"),
    ):
        assert res.status_code == 400 and "more than was deposited" in res.json()["detail"], res.text
    ok(admin_client.patch(f"{url}/{release}", json={"amount_dollars": 30}))
    assert ok(admin_client.get(f"/api/permits/{permit['id']}"))["fee_summary"]["escrow_held_cents"] == 0
    ok(agree(admin_client, "DELETE", f"{url}/{release}"))
    ok(agree(admin_client, "DELETE", f"{url}/{deposit}"))


def test_a_note_on_an_entry_is_saved_where_more_escrow_was_once_released(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    deposit = ok(entry(admin_client, permit, "escrow_deposit", 30), 201)["fee_entries"][-1]["id"]
    ok(entry(admin_client, permit, "escrow_refund", 30), 201)
    sql("UPDATE permit_fee_entries SET amount_cents = 100 WHERE id = %s", deposit)
    ok(admin_client.patch(f"/api/permits/{permit['id']}/fees/{deposit}", json={"notes": "Check 12"}))


def test_one_permits_escrow_does_not_cover_another_permits_release(admin_client, applicant_client):
    deposited, other = make_permit(admin_client, applicant_client), make_permit(admin_client, applicant_client)
    ok(entry(admin_client, deposited, "escrow_deposit", 100), 201)
    refused = entry(admin_client, other, "escrow_refund", 50)
    assert refused.status_code == 400 and "more than was deposited" in refused.json()["detail"], refused.text
