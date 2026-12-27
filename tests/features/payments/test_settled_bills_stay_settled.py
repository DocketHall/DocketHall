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

"""A waived bill is reopened before it is paid, and an import writes only to people who owe something new."""

import pytest

from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import make_bill, ok, sql, upload, upload_confirmed
from tests.support.questions import question as asked

URL = "/api/payments/bills/import-csv"
COLUMNS = "reference_number,bill_type,payer_name,payer_email,amount_due,due_date\n"


def settled(admin, status):
    bill = make_bill(admin, payer_email="pat@example.com")
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    return f"/api/payments/bills/{bill['id']}", bill["id"]


@pytest.mark.parametrize("status", ["waived", "refunded"])
@pytest.mark.parametrize("change", [{"payment_status": "paid"}, {"payment_status": "unpaid"}, {"amount_paid": "10"}])
def test_a_settled_bill_is_reopened_first(admin_client, status, change):
    url, bill_id = settled(admin_client, status)
    refused = admin_client.patch(url, json=change)
    assert refused.status_code == 409 and "question" not in refused.json()
    assert refused.json()["detail"] == f"This bill was {status}. Reopen it first, with a reason."
    assert tuple(sql("SELECT payment_status, COALESCE(amount_paid_cents, 0) FROM municipal_bills WHERE id = %s", bill_id)) == (status, 0)
    assert sql("SELECT count(*) FROM bill_transactions WHERE bill_id = %s", bill_id)[0] == 0


def test_other_details_of_a_waived_bill_can_be_corrected(admin_client):
    url, _ = settled(admin_client, "waived")
    assert ok(admin_client.patch(url, json={"payment_status": "waived", "notes": "Moved away"}))["notes"] == "Moved away"


def test_an_import_emails_what_is_owed_now_and_only_about_news(admin_client):
    mail_settings()
    part, same, waived = (make_bill(admin_client, bill_type="misc", reference_number=f"IMP-{n}", payer_email="pat@example.com",
                                    due_date="2099-12-01") for n in range(3))
    ok(admin_client.post(f"/api/payments/bills/{part['id']}/record-payment", json={"payment_amount": "60"}))
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", waived["id"])
    sql("DELETE FROM core_outbox")
    row = "misc,Pat Payer,pat@example.com,100.00"
    text = (
        f"{COLUMNS}IMP-0,{row},2099-12-31\nIMP-1,{row},2099-12-01\nIMP-2,{row},2099-12-31\nIMP-3,{row},2099-12-01\n")
    assert asked(upload(admin_client, URL, text, send_emails="true"))["because"][0] == "2 emails will be sent to payers."
    done = ok(upload_confirmed(admin_client, URL, text, send_emails="true"))
    assert done["emailed"] == 2
    told = {subject: body for _, subject, body in waiting_mail()}
    assert set(told) == {"[DocketHall] Changed Misc. Fee \u2014 IMP-0", "[DocketHall] New Misc. Fee \u2014 IMP-3"}
    changed = told["[DocketHall] Changed Misc. Fee \u2014 IMP-0"]
    assert "The city has changed bill IMP-0. Amount due: $40.00. Due date: 31 Dec 2099." in changed


def test_a_bill_listed_twice_is_emailed_once(admin_client):
    mail_settings()
    row = "misc,Pat Payer,pat@example.com"
    done = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,{row},5,\nIMP-1,{row},6,\n", send_emails="true"))
    assert done["emailed"] == 1
    [(_, subject, body)] = waiting_mail()
    assert subject.endswith("New Misc. Fee \u2014 IMP-1") and "Amount due: $6.00." in body
