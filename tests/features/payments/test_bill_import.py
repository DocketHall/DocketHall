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
"""Importing bills from a spreadsheet."""

import re

import pytest

from tests.support.payments import account, make_account, make_bill, meanwhile, ok, sql, upload

URL = "/api/payments/bills/import-csv"
COLUMNS = "reference_number,bill_type,account_number,payer_name,payer_email,amount_due,due_date\n"


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setattr("app.integrations.send_direct_email", lambda to, *_a, **_k: mails.append(to))
    return mails


def bill(reference):
    row = sql("SELECT row_to_json(b) FROM municipal_bills b WHERE reference_number = %s", reference)
    return row and row[0]


def test_rejected_rows_are_listed_and_the_rest_are_saved(admin_client):
    data = ok(upload(admin_client, URL, COLUMNS + (
        "IMP-1,citation,,Pat,,35.00,12/01/2026\n"
        "IMP-2,citation,,Pat,,lots,2026-12-01\n"
        "IMP-3,citation,,Pat,,35.00,someday\n"
        "IMP-4,citation,,Pat,not-an-address,35.00,2026-12-01\n"
        'IMP-5,citation,,Pat,"pat@example.com\nBcc: all@example.com",35.00,2026-12-01\n'
        'IMP-6,citation,,Pat,"pat@example.com\n",35.00,2026-12-01\n'
    )))
    assert (data["created"], data["skipped"]) == (1, 5)
    assert [(e["row"], e["reference_number"]) for e in data["errors"]] == [(n, f"IMP-{n - 1}") for n in range(3, 8)]
    assert bill("IMP-1")["due_date"] == "2026-12-01"
    assert not any(bill(f"IMP-{n}") for n in range(2, 7))


@pytest.mark.parametrize("status", ["paid", "certified_to_tax", "rolled_over"])
def test_a_settled_bill_is_left_alone(admin_client, status):
    made = make_bill(admin_client, reference_number="IMP-1")
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, made["id"])
    data = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Someone Else,,1.00,\n"))
    assert (data["updated"], data["skipped"]) == (0, 1)
    assert (bill("IMP-1")["amount_due"], bill("IMP-1")["payer_name"]) == ("$100.00", "Pat Payer")


def test_a_bill_paid_during_the_import_is_left_alone(admin_client):
    made = make_bill(admin_client, reference_number="IMP-1")
    res = meanwhile("UPDATE municipal_bills SET payment_status = 'paid' WHERE id = %s", (made["id"],),
                    lambda: upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Someone Else,,1.00,\n"))
    assert ok(res)["skipped"] == 1
    assert bill("IMP-1")["payer_name"] == "Pat Payer"


def test_the_amount_of_a_partly_paid_bill_is_kept(admin_client):
    made = make_bill(admin_client, reference_number="IMP-1")
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "40"}))
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,New Name,,1.00,\n"))
    assert (bill("IMP-1")["amount_due"], bill("IMP-1")["payer_name"]) == ("$100.00", "New Name")


def test_account_balances_follow_the_imported_bills(admin_client):
    first, second = make_account(admin_client, "OLD-1"), make_account(admin_client, "NEW-1")
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,OLD-1,Pat,,75.00,\n,utility,NEW-1,Pat,,5.00,\n"))
    assert (account(first["id"])["previous_balance"], account(second["id"])["previous_balance"]) == (75, 5)
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,NEW-1,Pat,,75.00,\n"))
    assert (account(first["id"])["previous_balance"], account(second["id"])["previous_balance"]) == (0, 80)


def test_an_import_over_the_row_limit_saves_nothing(admin_client, monkeypatch):
    from app.payments import bill_imports

    monkeypatch.setattr(bill_imports, "MAX_BILLS_CSV_ROWS", 2)
    res = upload(admin_client, URL, COLUMNS + "".join(f"IMP-{n},citation,,Pat,,5.00,\n" for n in range(3)))
    assert res.status_code == 400 and "maximum of 2 rows" in res.json()["detail"]
    assert bill("IMP-0") is None


def test_a_file_over_the_size_limit_is_refused(admin_client):
    assert upload(admin_client, URL, ("x" * 99 + "\n") * 52_429).status_code == 413


def test_one_import_sends_a_limited_number_of_emails(admin_client, monkeypatch, sent):
    from app.payments import bill_imports

    monkeypatch.setattr(bill_imports, "MAX_BILLS_CSV_EMAILS", 2)
    rows = COLUMNS + "".join(f"IMP-{n},citation,,Pat,pat{n}@example.com,5.00,\n" for n in range(4))
    data = ok(upload(admin_client, URL, rows, send_emails="true"))
    assert (data["created"], data["emailed"]) == (4, 2)
    assert sent == [["pat0@example.com"], ["pat1@example.com"]]


def test_demo_sites_import_nothing(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Pat,,5.00,\n").status_code == 403


def test_made_up_reference_numbers_cannot_be_guessed(admin_client):
    ok(upload(admin_client, URL, f"{COLUMNS},citation,,Import One,,5.00,\n"))
    imported = sql("SELECT reference_number FROM municipal_bills WHERE payer_name = 'Import One'")[0]
    for prefix, reference in (("CITA", imported), ("CIT", make_bill(admin_client)["reference_number"])):
        assert re.fullmatch(prefix + r"-\d{5}-[0-9A-F]{8}", reference)
