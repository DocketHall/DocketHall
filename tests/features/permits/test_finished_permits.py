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

"""A finished permit is not open work, and only money already owed or taken still moves on a revoked one."""

import pytest
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import make_expiring_license, set_status, sign_up

FINISHED = ["denied", "closed", "revoked", "withdrawn", "expired", "cancelled"]


def entry(client, permit, kind, dollars):
    return client.post(f"/api/permits/{permit['id']}/fees", json={"entry_type": kind, "description": kind, "amount_dollars": dollars})


@pytest.mark.parametrize("status", ["revoked", "cancelled"])
def test_a_revoked_permit_takes_money_but_no_new_charges(admin_client, applicant_client, status):
    permit = make_permit(admin_client, applicant_client)
    fee = ok(entry(admin_client, permit, "fee", 10), 201)["fee_entries"][-1]
    set_status(permit, status)
    url = f"/api/permits/{permit['id']}"
    fee_url = f"{url}/fees/{fee['id']}"
    for res in (
        entry(admin_client, permit, "fee", 10),
        entry(admin_client, permit, "escrow_deposit", 10),
        admin_client.patch(fee_url, json={"amount_dollars": 5}),
        admin_client.patch(fee_url, json={"status": "unpaid"}),
        admin_client.delete(fee_url),
        admin_client.post(f"{url}/fees/calculate", json={"square_feet": 100, "add_to_ledger": True}),
        admin_client.patch(url, json={"fee_amount": "$999.00"}),
    ):
        assert res.status_code == 409 and status in res.json()["detail"], res.text
    ok(entry(admin_client, permit, "payment", 50), 201)
    ok(entry(admin_client, permit, "refund", 20), 201)
    ok(entry(admin_client, permit, "waiver", 5), 201)
    ok(admin_client.patch(fee_url, json={"status": "waived"}))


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
    renewal = ok(applicant_client.post(f"/api/permits/{permit_id}/renew"), 201)
    set_status(renewal, status)
    listed = ok(admin_client.get("/api/permits/renewals/upcoming?days=60"))["items"]
    assert any(i["category"] == "business_license" and i["source_id"] == permit_id for i in listed) == due
