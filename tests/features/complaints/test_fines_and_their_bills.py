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

"""Which bill a case's fine changes, the largest fine, and who is told of a contested citation."""

import pytest
from app.db import pool
from app.modules.citations.bills import bill_fine

from tests.support.assistant import done
from tests.support.complaints import staff
from tests.support.payments import make_bill, ok, set_on_bill, sql, uid

CONTEST = "/api/payments/public/bills/contest"


def save_fine(complaint, cents):
    with pool.connection() as conn, conn.transaction():
        bill_fine(conn, complaint_number=complaint, property_address="1 Elm St", ordinance_section="4-2", fine_cents=cents)


def billed(complaint):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT bill_type, amount_due_cents FROM municipal_bills WHERE account_number = %s ORDER BY id", (complaint,)
        ).fetchall()
    return [tuple(r) for r in rows]


def test_a_bill_that_does_not_record_its_fine_is_read_from_its_first_line(admin_client):
    complaint = f"CMP-{uid()}"
    save_fine(complaint, 5000)
    sql("DELETE FROM citation_bills WHERE bill_id = (SELECT id FROM municipal_bills WHERE account_number = %s)", complaint)
    save_fine(complaint, 5000)
    assert billed(complaint) == [("citation", 5000)]
    save_fine(complaint, 7500)
    assert billed(complaint) == [("citation", 7500)]


def test_a_fine_never_changes_a_bill_of_another_kind(admin_client):
    complaint = f"CMP-{uid()}"
    save_fine(complaint, 5000)
    make_bill(admin_client, bill_type="utility", account_number=complaint, amount_due="$40.00")
    save_fine(complaint, 7500)
    assert billed(complaint) == [("citation", 7500), ("utility", 4000)]


def test_a_million_dollar_citation_can_be_issued_and_paid_through_the_assistant(admin_client):
    bill = done("create_citation", payer_name="Pat", description="Parking", amount_due="$1,000,000")["reference_number"]
    assert done("record_bill_payment", reference_number=bill, amount_paid="1000000")["payment_status"] == "paid"


def contest(client, reference):
    return client.post(CONTEST, json={
        "reference_number": reference, "verify": "payer", "reason": "Not my car", "contact_phone": "651-555-0100"})


def test_a_contest_needs_the_citation_number(anon_client):
    res = contest(anon_client, "  ")
    assert res.status_code == 422 and res.json()["detail"][0]["loc"] == ["body", "reference_number"], res.text


def test_a_citation_is_contested_once(admin_client, anon_client):
    reference = make_bill(admin_client)["reference_number"]
    ok(contest(anon_client, reference))
    res = contest(anon_client, reference)
    assert (res.status_code, res.json()["detail"]) == (409, "Citation has already been contested")


def test_another_bills_contest_does_not_make_this_one_contested(admin_client, anon_client):
    ok(contest(anon_client, make_bill(admin_client)["reference_number"]))
    paid = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{paid['id']}/record-payment", json={"payment_amount": "100.00"}))
    utility = make_bill(admin_client, bill_type="utility")
    set_on_bill(utility["id"], dispute_status="contested")
    for bill in (paid, utility):
        res = contest(anon_client, bill["reference_number"])
        assert (res.status_code, res.json()["detail"]) == (404, "Unpaid citation not found")


def add_contested(kind="citation", dispute="contested", payment="unpaid"):
    bill = sql(
        "INSERT INTO municipal_bills (reference_number, bill_type, amount_due_cents, payment_status) "
        "VALUES (%s, %s, 2500, %s) RETURNING id", f"B-{uid()}", kind, payment)[0]
    set_on_bill(bill, dispute_status=dispute)
    return bill


def in_the_bell(client):
    items = ok(client.get("/api/notifications/pending"))["items"]
    return [i["key"] for i in items if i["key"].startswith("citation-contested-")]


def test_the_bell_lists_only_contested_citations_that_are_still_owed(admin_client):
    waiting = [add_contested(), add_contested(payment="partial")]
    add_contested(kind="utility")
    add_contested(dispute="")
    add_contested(payment="paid")
    assert sorted(in_the_bell(admin_client)) == sorted(f"citation-contested-{made}" for made in waiting)


@pytest.mark.parametrize(("permission", "role"), [
    ("complaints.manage", "non_admin_staff"),
    ("citations.manage", "applicant"),
])
def test_only_staff_who_manage_citations_are_told_of_a_contest(api_app, admin_client, permission, role):
    add_contested()
    assert in_the_bell(staff(api_app, permission, role=role)) == []
