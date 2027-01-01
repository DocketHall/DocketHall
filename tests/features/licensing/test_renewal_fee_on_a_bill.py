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

"""A renewal whose fee is on a bill of its own: what the permit says, and what happens when the bill is paid."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.payments import stripe_api
from tests.features.licensing.test_renewal_bills import generate, now_costs
from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import WEBHOOK_SECRET, deliver, event, make_bill, make_permit, ok, sql, upload_confirmed
from tests.support.permits import make_expiring_license, set_status
from tests.support.questions import agree, question as asked
from tests.support.waiting import blocked_sessions, wait_until


@pytest.fixture()
def renewal(admin_client, applicant_client):
    """A renewal of a type that is issued on payment, and its unpaid bill of $80."""
    license_id, year = make_expiring_license(admin_client, applicant_client)
    now_costs(license_id, fee_amount_cents=8000)
    sql("UPDATE permit_types SET pricing_mode = 'fixed_instant', base_fee_cents = 8000, auto_issue_on_payment = TRUE, "
        "workflow_template = '[]'::jsonb")
    generate(admin_client)
    permit = ok(agree(applicant_client, "POST", f"/api/permits/{license_id}/renew"), 201)
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    reference = f"REN-LIC-{license_id}-{year}"
    return permit["id"], reference, sql("SELECT id FROM municipal_bills WHERE reference_number = %s", reference)[0]


def seen(client, pid):
    return ok(client.get(f"/api/permits/{pid}"))


def pay(admin, bill_id, amount="80"):
    return ok(admin.post(f"/api/payments/bills/{bill_id}/record-payment", json={"payment_amount": amount}))


def test_the_permit_names_the_bill_and_not_a_fee_to_add(admin_client, applicant_client, renewal):
    pid, reference, bill_id = renewal
    make_bill(admin_client)  # nothing to do with it, and neither is another license
    sql("UPDATE permits SET expires_at = now() WHERE id = %s", make_permit(admin_client, applicant_client)["id"])
    for client in (admin_client, applicant_client):
        permit = seen(client, pid)
        assert not permit["unassessed_listed_fee"]
        assert permit["fee_on_bill"] == {
            "reference_number": reference, "payment_status": "unpaid", "owed_cents": 8000, "text": f"The fee is on bill {reference}, and $80.00 of it is unpaid."}
        assert permit["payment_text"] == "Unpaid, on a bill"
    sql("UPDATE permit_types SET auto_issue_on_payment = FALSE")
    pay(admin_client, bill_id, "30")
    assert seen(admin_client, pid)["fee_on_bill"]["owed_cents"] == 5000
    pay(admin_client, bill_id, "50")
    permit = seen(admin_client, pid)
    assert (permit["fee_on_bill"]["text"], permit["payment_text"]) == (f"The fee is on bill {reference}, which is paid.", "Paid, on a bill")


def test_a_waived_bill_is_not_called_paid(admin_client, renewal):
    pid, reference, bill_id = renewal
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{bill_id}", json={"payment_status": "waived"}))
    permit = seen(admin_client, pid)
    assert (permit["fee_on_bill"]["text"], permit["payment_text"]) == (f"The fee is on bill {reference}, which was waived.", "Waived, on a bill")


def test_a_refunded_bill_leaves_the_fee_to_be_charged(admin_client, renewal):
    pid, _, bill_id = renewal
    sql("UPDATE municipal_bills SET payment_status = 'refunded' WHERE id = %s", bill_id)
    permit = seen(admin_client, pid)
    assert (permit["fee_on_bill"], permit["unassessed_listed_fee"]) == (None, "$80.00")


def test_an_unpaid_bill_does_not_hold_the_renewal_but_the_holder_is_told(admin_client, renewal):
    pid, reference, _ = renewal
    mail_settings()
    ok(admin_client.patch(f"/api/permits/{pid}", json={"status": "issued"}))
    [body] = [body for _, subject, body in waiting_mail() if "Issued" in subject]
    assert f"The fee is on bill {reference}, and $80.00 of it is unpaid." in body


def test_closing_asks_about_the_unpaid_bill(admin_client, renewal):
    pid, reference, _ = renewal
    set_status({"id": pid}, "issued")
    question = asked(admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"}))
    assert question["because"] == [f"The fee is on bill {reference}, and $80.00 of it is unpaid."]


HOW = {
    "recorded": lambda admin, anon, bill_id: pay(admin, bill_id),
    "marked": lambda admin, anon, bill_id: ok(agree(admin, "PATCH", f"/api/payments/bills/{bill_id}", json={"payment_status": "paid"})),
    "online": lambda admin, anon, bill_id: [ok(deliver(anon, event("bill", bill_id, 8000, session_id="cs_test_renewal"))) for _ in range(2)],
}


@pytest.mark.parametrize("how", HOW)
def test_paying_the_bill_issues_the_renewal_once(admin_client, anon_client, monkeypatch, renewal, how):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    pid, _, bill_id = renewal
    mail_settings()
    HOW[how](admin_client, anon_client, bill_id)
    assert seen(admin_client, pid)["status"] == "issued"
    assert len([1 for _, subject, _ in waiting_mail() if subject.endswith(": Issued")]) == 1


def test_a_part_payment_issues_nothing(admin_client, renewal):
    pid, _, bill_id = renewal
    pay(admin_client, bill_id, "30")
    assert seen(admin_client, pid)["status"] == "submitted"


def test_a_paid_bill_waits_for_what_holds_the_renewal(admin_client, renewal):
    pid, _, bill_id = renewal
    sql("UPDATE permit_uses SET requires_plans = TRUE")
    pay(admin_client, bill_id)
    permit = seen(admin_client, pid)
    assert permit["status"] == "submitted"
    held = [entry["action"] for entry in permit["activity_log"]].count("Auto-Issue Held")
    assert held == 1
    # Correcting something else about the paid bill is no new payment.
    ok(admin_client.patch(f"/api/payments/bills/{bill_id}", json={"notes": "Paid by the owner"}))
    assert [entry["action"] for entry in seen(admin_client, pid)["activity_log"]].count("Auto-Issue Held") == 1


def test_a_fee_added_to_the_renewal_itself_is_still_waited_for(admin_client, renewal):
    pid, _, bill_id = renewal
    ok(agree(admin_client, "POST", f"/api/permits/{pid}/fees", json={"entry_type": "fee", "amount_dollars": 5, "description": "Copy"}), 201)
    pay(admin_client, bill_id)
    assert seen(admin_client, pid)["status"] == "submitted"


def test_what_is_paid_on_the_renewal_itself_does_not_pay_the_bill(admin_client, renewal):
    pid, _, _ = renewal
    for kind in ("fee", "payment"):
        ok(agree(admin_client, "POST", f"/api/permits/{pid}/fees", json={"entry_type": kind, "amount_dollars": 5, "description": "Copy"}), 201)
    permit = seen(admin_client, pid)
    assert (permit["payment_status"], permit["status"]) == ("paid", "submitted")


def test_only_the_renewal_of_that_license_goes_on(admin_client, applicant_client, renewal):
    from app.db import pool
    from app.modules.permits.renewals.bills import renewals_charged_on

    pid, reference, _ = renewal
    make_permit(admin_client, applicant_client)
    with pool.connection() as conn:
        assert (renewals_charged_on(conn, reference), renewals_charged_on(conn, "MISC-1")) == ([pid], [])


@pytest.mark.parametrize("how", ["recorded", "marked paid", "online"])
def test_a_payment_waits_for_the_permit_before_it_takes_the_bill(admin_client, renewal, monkeypatch, how):
    """Revoking takes the permit and then its bill. In the other order, each could hold what the other waits for."""
    from app.db import pool

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    pid, _reference, bill_id = renewal
    make_bill(admin_client)
    sql("UPDATE municipal_bills SET notes = 'now stored after the other one' WHERE id = %s", bill_id)
    url = f"/api/payments/bills/{bill_id}"
    pays = {
        "recorded": lambda: admin_client.post(f"{url}/record-payment", json={"payment_amount": "80"}),
        "marked paid": lambda: agree(admin_client, "PATCH", url, json={"payment_status": "paid"}),
        "online": lambda: deliver(admin_client, event("bill", bill_id, 8000)),
    }[how]
    with ThreadPoolExecutor(1) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (pid,))
            job = threads.submit(pays)
            wait_until(lambda: blocked_sessions() or job.done(), required=False)
            assert blocked_sessions(), "the payment did not wait for the permit"
            conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE NOWAIT", (bill_id,))
        ok(job.result(timeout=15))
    assert seen(admin_client, pid)["status"] == "issued"


def test_a_payment_locks_only_the_renewal_that_waits_for_it(admin_client, applicant_client, renewal):
    from app.db import pool
    from app.payments.paid_bills import lock_before_payment

    pid, _reference, bill_id = renewal
    other = make_permit(admin_client, applicant_client)["id"]
    with pool.connection() as conn, conn.transaction():
        lock_before_payment(conn, bill_id)
        with pool.connection() as second:
            free = second.execute("SELECT id FROM permits WHERE id = ANY(%s) FOR UPDATE SKIP LOCKED", ([pid, other],)).fetchall()
    assert [row["id"] for row in free] == [other]


@pytest.mark.parametrize("way", ["edit", "import"])
def test_lowering_the_bill_to_what_was_paid_issues_the_renewal(admin_client, renewal, way):
    pid, reference, bill_id = renewal
    pay(admin_client, bill_id, "30")
    if way == "edit":
        ok(admin_client.patch(f"/api/payments/bills/{bill_id}", json={"amount_due": "30"}))
    else:
        ok(upload_confirmed(admin_client, "/api/payments/bills/import-csv", f"reference_number,bill_type,payer_name,amount_due\n{reference},license,Pat,30\n"))
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill_id) == ("paid",)
    assert seen(admin_client, pid)["status"] == "issued"
