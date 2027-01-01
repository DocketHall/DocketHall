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

from app import registry
from app.payments.bill_queries import partly_paid_bills, upsert_open_bill
from tests.support.days import day
from tests.support.payments import account, clerk, make_account, make_bill, meanwhile, ok, sql, upload, upload_confirmed
from tests.support.questions import agree, question
from tests.support.uploads import EMPTY, limit_size, refusal

URL = "/api/payments/bills/import-csv"
COLUMNS = "reference_number,bill_type,account_number,payer_name,payer_email,amount_due,due_date\n"


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *_a, **_k: mails.append(to) or 1)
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
    assert (data["created"], data["skipped"]) == (2, 4)
    assert [(e["row"], e["reference_number"]) for e in data["errors"]] == [(n, f"IMP-{n - 1}") for n in range(3, 7)]
    assert bill("IMP-1")["due_date"] == "2026-12-01"
    assert not any(bill(f"IMP-{n}") for n in range(2, 6))
    assert bill("IMP-6")["payer_email"] == "pat@example.com"  # only the space around a cell is dropped


@pytest.mark.parametrize("status", ["paid", "certified_to_tax", "rolled_over"])
def test_a_settled_bill_is_left_alone(admin_client, status):
    made = make_bill(admin_client, reference_number="IMP-1")
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, made["id"])
    data = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Someone Else,,1.00,\n"))
    assert (data["updated"], data["skipped"]) == (0, 1)
    assert (bill("IMP-1")["amount_due_cents"], bill("IMP-1")["payer_name"]) == (10000, "Pat Payer")


def test_a_bill_paid_during_the_import_is_left_alone(admin_client):
    made = make_bill(admin_client, reference_number="IMP-1")
    res = meanwhile("UPDATE municipal_bills SET payment_status = 'paid' WHERE id = %s", (made["id"],),
                    lambda: upload(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Someone Else,,1.00,\n"))
    assert ok(res)["skipped"] == 1
    assert bill("IMP-1")["payer_name"] == "Pat Payer"


def test_the_other_details_of_a_partly_paid_bill_can_change(admin_client):
    made = make_bill(admin_client, reference_number="IMP-1")
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "40"}))
    ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,citation,,New Name,,100.00,\n"))
    assert (bill("IMP-1")["amount_due_cents"], bill("IMP-1")["payer_name"]) == (10000, "New Name")


def test_account_balances_follow_the_imported_bills(admin_client):
    first, second = make_account(admin_client, "OLD-1"), make_account(admin_client, "NEW-1")
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,OLD-1,Pat,,75.00,\n,utility,NEW-1,Pat,,5.00,\n"))
    assert (account(first["id"])["previous_balance"], account(second["id"])["previous_balance"]) == (75, 5)
    ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,utility,NEW-1,Pat,,75.00,\n"))
    assert (account(first["id"])["previous_balance"], account(second["id"])["previous_balance"]) == (0, 80)


def test_an_import_over_the_row_limit_saves_nothing(admin_client, monkeypatch):
    monkeypatch.setattr("app.answers.csv_utils.MAX_UPLOAD_ROWS", 2)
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
        assert re.fullmatch(prefix + r"-\d{5,}-[0-9A-F]{8}", reference)


def audits():
    return sql("SELECT json_agg(summary ORDER BY id) FROM core_audit_log WHERE action = 'bill.import_csv'")[0]


def bills():
    return sql("SELECT count(*) FROM municipal_bills")[0]


def test_an_empty_file_is_refused_and_one_with_only_headings_adds_nothing(admin_client):
    res = upload(admin_client, URL, "")
    assert refusal(res) == EMPTY
    assert audits() is None
    assert ok(upload(admin_client, URL, COLUMNS)) == {"created": 0, "updated": 0, "skipped": 0, "emailed": 0, "errors": []}
    assert audits() == ["created=0, updated=0, skipped=0, emailed=0"]


def test_an_import_of_exactly_the_row_limit_is_saved(admin_client, monkeypatch):
    monkeypatch.setattr("app.answers.csv_utils.MAX_UPLOAD_ROWS", 2)
    assert ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,Pat,,5,\nIMP-2,misc,,Pat,,5,\n"))["created"] == 2


@pytest.mark.parametrize(("amount", "problem"), [
    ("", "Invalid amount_due: Enter an amount above zero, such as $65.00"),
    ("0.00", "Invalid amount_due: Enter an amount above zero, such as $65.00"),
    ("-5.00", "Invalid amount_due: Enter an amount above zero, such as $65.00"),
    ("12.345", "Invalid amount_due: Enter a dollar amount, such as $1,234.50"),
])
def test_an_amount_that_cannot_be_billed_is_reported(admin_client, amount, problem):
    data = ok(upload(admin_client, URL, f"{COLUMNS}imp-1,misc,,Pat,bad address,{amount},someday\n"))
    assert data["errors"] == [{"row": 2, "reference_number": "IMP-1", "error": problem}]  # only the first problem
    assert bills() == 0


@pytest.mark.parametrize(("amount", "cents"), [("$1,234.50", 123450), ("0.07", 7), ("1.1", 110), (" 8 ", 800), ("1000000.29", 100000029)])
def test_amounts_are_saved_as_exact_cents(admin_client, amount, cents):
    ok(upload(admin_client, URL, f'{COLUMNS}IMP-1,misc,,Pat,,"{amount}",\n'))
    assert bill("IMP-1")["amount_due_cents"] == cents


def test_a_rejected_row_without_a_reference_is_named_by_its_account_or_payer(admin_client):
    data = ok(upload(admin_client, URL, f"{COLUMNS},misc, A-1 ,Pat,,x,\n,misc,,Pat,not-an-address,5,\n,misc,,,,5,13/45/2026\n"))
    assert [tuple(e.values()) for e in data["errors"]] == [
        (2, "A-1", "Invalid amount_due: Enter a dollar amount, such as $1,234.50"),
        (3, "Pat", "Invalid payer_email"),
        (4, "", "Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY"),
    ]


def test_every_column_is_saved(admin_client):
    ok(upload(admin_client, URL, (
        "\ufeffreference_number,bill_type,account_number,payer_name,payer_email,service_address,description,amount_due,due_date,extra\n"
        " imp-1 , CITATION , a-1 , Pat , pat@example.com , 1 Main St , Parking , 35 , 12/1/26 , ignored , \n"
        "\n"
        "IMP-2\n"
    )))
    saved = bill("IMP-1")
    assert {k: saved[k] for k in ("bill_type", "account_number", "payer_name", "payer_email", "service_address", "description",
                                  "amount_due_cents", "due_date", "payment_status", "created_by")} == {
        "bill_type": "citation", "account_number": "a-1", "payer_name": "Pat", "payer_email": "pat@example.com",
        "service_address": "1 Main St", "description": "Parking", "amount_due_cents": 3500, "due_date": "2026-12-01",
        "payment_status": "unpaid", "created_by": "admin",
    }
    assert bill("IMP-2") is None


def test_a_file_in_another_encoding_is_still_read(admin_client):
    raw = f"{COLUMNS}IMP-1,misc,,Zo\u00eb,,5,\n".encode("latin-1")
    ok(admin_client.post(URL, files={"file": ("b.csv", raw, "text/csv")}))
    assert bill("IMP-1")["payer_name"] == "Zo\u00eb"


def test_a_row_with_a_missing_or_unknown_type_is_left_out(admin_client):
    data = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1, ,,Pat,,5,\nIMP-2,Citatoin,,Pat,,5,\nIMP-3,Citation,,Pat,,5,\n"))
    expected = "; expected one of: utility, citation, license, misc"
    assert [tuple(e.values()) for e in data["errors"]] == [
        (2, "IMP-1", f"Missing bill_type{expected}"), (3, "IMP-2", f'Unknown bill_type "Citatoin"{expected}')]
    assert (data["created"], bills(), bill("IMP-3")["bill_type"]) == (1, 1, "citation")


def test_a_file_without_the_type_column_imports_nothing(admin_client):
    data = ok(upload(admin_client, URL, "reference_number,amount_due\nIMP-1,5\n"))
    assert (data["created"], data["skipped"], bills()) == (0, 1, 0)


def test_a_long_unknown_type_is_cut_short_in_the_message(admin_client):
    data = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,{'x' * 41},,,,5,\n"))
    assert data["errors"][0]["error"].startswith(f'Unknown bill_type "{"x" * 40}";')


def test_a_reference_listed_twice_keeps_the_later_row(admin_client):
    data = ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,First,,5,\nimp-1,license,,Second,,7,2027-01-05\n"))
    assert (data["created"], data["updated"], data["skipped"]) == (1, 1, 0)
    saved = bill("IMP-1")
    assert (saved["bill_type"], saved["payer_name"], saved["amount_due_cents"], saved["due_date"]) == ("license", "Second", 700, "2027-01-05")
    assert bills() == 1


def test_a_bill_that_is_no_longer_a_utility_bill_leaves_its_accounts_balance(admin_client):
    made = make_account(admin_client, "OLD-1")
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,OLD-1,,,75,\nIMP-2,utility,old-1,,,5,\n"))
    assert account(made["id"])["previous_balance"] == 80
    ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,misc,OLD-1,,,75,\nIMP-3,utility,OLD-1,,,lots,\n"))
    assert account(made["id"])["previous_balance"] == 5


def test_utility_bills_cannot_be_imported_while_that_is_turned_off(admin_client):
    sql("""UPDATE core_modules SET features = '{"csv_import": false}' WHERE module_id = 'utilities'""")
    res = upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,Pat,,5,\nIMP-2,utility,,Pat,,not checked,\n")
    assert (res.status_code, res.json()["detail"]) == (404, "Utility CSV import is turned off")
    assert bills() == 0 and audits() is None
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,Pat,,5,\n"))
    refused = upload(clerk("citations.manage"), URL, f"{COLUMNS}IMP-2,utility,,Pat,,5,\n")
    assert refused.status_code == 403  # who may do it is checked first


def test_a_failure_late_in_the_file_saves_none_of_it(admin_client, monkeypatch):
    make_account(admin_client, "A-1")

    def fail(*_):
        raise RuntimeError("cannot save the balance")

    monkeypatch.setattr("app.payments.bill_imports.carry_charge_forward", fail)
    with pytest.raises(RuntimeError):
        upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,Pat,,5,\n,misc,,Pat,,5,\nIMP-2,utility,A-1,,,5,\n")
    assert bills() == 0 and audits() is None


def test_each_saved_bill_with_an_address_is_emailed(admin_client, monkeypatch):
    mails = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **over: mails.append((to, subject, body, over)) or 1)
    make_bill(admin_client, reference_number="IMP-9")
    sql("UPDATE municipal_bills SET payment_status = 'paid' WHERE reference_number = 'IMP-9'")
    columns = COLUMNS.replace("amount_due,", "amount_due,description,")
    rows = (f"{columns}IMP/1,citation,,Pat,pat@example.com,1234.5,Parking,12/1/2099\n"
            "IMP-2,utility,,,sam@example.com,5,,\n"
            "IMP-3,misc,,No Address,,5,,\n"
            "IMP-4,misc,,Bad Row,bad@example.com,lots,,\n"
            "IMP-9,misc,,Settled,settled@example.com,5,,\n"
            "IMP-2,utility,,,sam@example.com,6,,\n")
    data = ok(upload(admin_client, URL, rows, send_emails="true"))
    assert (data["created"], data["updated"], data["skipped"], data["emailed"]) == (3, 1, 2, 2)
    assert [(to, subject, over["link_path"]) for to, subject, _, over in mails] == [
        (["pat@example.com"], "New Municipal Citation \u2014 IMP/1", "/pay?ref=IMP%2F1"),
        (["sam@example.com"], "New Utility Bill \u2014 IMP-2", "/pay?ref=IMP-2"),  # listed twice, emailed once
    ]
    assert mails[0][2] == (
        "Hello Pat,\n\nThe city has issued citation IMP/1 for Parking. Amount due: $1,234.50. Due date: 1 Dec 2099.\n\n"
        "Look up and pay online with Reference #IMP/1 and one more detail from your bill: your account number, street number, or last name. "
        "Or contact City Hall to pay.\n\n"
        "To contest it or ask for a hearing, go to http://testserver/citations and look up citation number IMP/1, then select Contest. "
        "Or contact City Hall.")
    assert mails[1][2].startswith(
        "Hello Resident,\n\nThe city has issued bill IMP-2. Amount due: $6.00. Due date: Upon receipt.\n\n")
    assert mails[1][2].endswith("last name, or the amount billed. Or contact City Hall to pay.")
    assert audits() == ["created=3, updated=1, skipped=2, emailed=2"]


def test_a_numbered_bill_is_emailed_under_its_final_reference(admin_client, monkeypatch):
    links = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda *_, link_path, **__: links.append(link_path))
    ok(upload(admin_client, URL, f"{COLUMNS},misc,,Pat,pat@example.com,5,\n", send_emails="true"))
    assert links == ["/pay?ref=" + sql("SELECT reference_number FROM municipal_bills")[0]]


def test_nobody_is_emailed_unless_asked(admin_client, sent):
    assert ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,misc,,Pat,pat@example.com,5,\n"))["emailed"] == 0
    assert sent == []


@pytest.mark.parametrize("opening", [75, -20])
def test_an_import_keeps_a_balance_that_has_no_bill_behind_it(admin_client, opening):
    made = make_account(admin_client, "A-1", previous_balance=opening)
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,a-1,,,10,\nIMP-2,utility,A-1,,,5,\n"))
    assert account(made["id"])["previous_balance"] == opening + 15
    ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,utility,A-1,,,12,\n"))
    assert account(made["id"])["previous_balance"] == opening + 17


def test_the_email_about_a_partly_paid_bill_has_what_is_owed_now(admin_client, monkeypatch):
    bodies = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda _to, _subject, body, **_: bodies.append(body))
    made = make_bill(admin_client, reference_number="IMP-1")
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "40"}))
    bodies.clear()
    ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,citation,,Pat,pat@example.com,100.00,\n", send_emails="true"))
    assert len(bodies) == 1 and "Amount due: $60.00." in bodies[0]


def test_bills_can_be_imported_without_the_module_that_keeps_the_accounts(admin_client, monkeypatch):
    made = make_account(admin_client, "A-1")
    ok(upload(admin_client, URL, f"{COLUMNS}IMP-1,utility,A-1,,,75,\n"))
    monkeypatch.delitem(registry._REGISTERED, "utilities")
    assert ok(upload_confirmed(admin_client, URL, f"{COLUMNS}IMP-1,misc,A-1,,,75,\nIMP-2,misc,,Pat,,5,\n"))["skipped"] == 0
    assert [bill(f"IMP-{n}")["bill_type"] for n in (1, 2)] == ["misc", "misc"]
    # The import leaves the module's table alone.
    assert sql("SELECT previous_balance_cents FROM utility_accounts WHERE id = %s", made["id"])[0] == 7500


def test_a_file_of_exactly_the_largest_size_is_read(admin_client, monkeypatch):
    text = f"{COLUMNS}IMP-1,citation,,Pat,,35.00,2026-12-01\n"
    limit_size(monkeypatch, "SPREADSHEET", len(text.encode()))
    assert ok(upload(admin_client, URL, text))["created"] == 1
    assert upload(admin_client, URL, text + "\n").status_code == 413


def test_rows_for_nobody_are_named_before_they_are_saved(admin_client):
    """A bill without a payer, an address or an account reaches nobody. It was once made without a word."""
    columns = "reference_number,bill_type,account_number,payer_name,service_address,amount_due\n"
    rows = f"{columns}IMP-1,citation,,Pat,,35\nIMP-2,citation,,,1 Elm St,35\nIMP-3,citation,A-1,,,35\nIMP-4,citation,,,,35\n"
    asked = upload(admin_client, URL, rows)
    assert asked.status_code == 409
    said = asked.json()["question"]
    assert said["because"] == ["Row 5, IMP-4: no payer and no address."]
    assert (said["title"], said["button"], said["danger"]) == ("Import 4 bills?", "Import", False)
    assert bill("IMP-1") is None
    assert ok(upload_confirmed(admin_client, URL, rows))["created"] == 4
    assert upload(admin_client, URL, "\n".join(rows.splitlines()[:4]).replace("IMP-", "NEW-")).status_code == 200
    asked = upload(admin_client, URL, columns + "".join(f"MANY-{n},citation,,,,35\n" for n in range(22)))
    twenty = upload(admin_client, URL, columns + "".join(f"FEW-{n},citation,,,,35\n" for n in range(20)))
    assert len(twenty.json()["question"]["because"]) == 20
    assert asked.json()["question"]["because"][-2:] == ["Row 21, MANY-19: no payer and no address.", "2 more rows without a payer or an address."]


HEAD = "reference_number,bill_type,payer_name,amount_due\n"


def money(reference) -> tuple:
    return sql("SELECT payment_status, amount_due_cents, COALESCE(amount_paid_cents, 0), paid_at IS NOT NULL FROM municipal_bills WHERE reference_number = %s", reference)


@pytest.fixture()
def part_paid(admin_client):
    """A license fee of $100 with $40 paid."""
    made = make_bill(admin_client, bill_type="license", reference_number="LIC-1")
    ok(admin_client.post(f"/api/payments/bills/{made['id']}/record-payment", json={"payment_amount": "40"}))
    return f"/api/payments/bills/{made['id']}"


def imported(client, amount):
    [problem] = ok(upload_confirmed(client, URL, f"{HEAD}LIC-1,license,Pat Payer,{amount}\n"))["errors"] or [None]
    return problem and problem["error"]


def edited(client, amount, url):
    res = client.patch(url, json={"amount_due": amount})
    return None if res.status_code == 200 else res.json()["detail"][0]["msg"] if isinstance(res.json()["detail"], list) else res.json()["detail"]


@pytest.mark.parametrize("way", ["import", "edit"])
def test_a_partly_paid_bill_cannot_ask_for_less_than_was_paid(admin_client, part_paid, way):
    def change(amount):
        return imported(admin_client, amount) if way == "import" else edited(admin_client, amount, part_paid)

    why = "$40.00 was already paid on this bill, so it cannot ask for less. Refund the difference first"
    assert change("39.99") == (f"{why}. Nothing in this row was changed" if way == "import" else why)
    assert money("LIC-1") == ("partial", 10000, 4000, False)
    assert change("120") is None
    assert money("LIC-1") == ("partial", 12000, 4000, False)
    assert change("40") is None
    assert money("LIC-1") == ("paid", 4000, 4000, True)


def test_only_the_partly_paid_bills_of_a_file_are_locked_early(admin_client, part_paid):
    """What waits for them is locked with them, so naming others would make people wait for nothing."""
    from app.db import pool

    other = make_bill(admin_client, bill_type="license", reference_number="LIC-2")
    ok(admin_client.post(f"/api/payments/bills/{other['id']}/record-payment", json={"payment_amount": "40"}))
    make_bill(admin_client, bill_type="license", reference_number="LIC-3")
    with pool.connection() as conn:
        assert partly_paid_bills(conn, ["LIC-1", "LIC-3", "NONE"]) == [int(part_paid.rpartition("/")[2])]


def test_a_wrong_payment_can_be_lowered_with_the_amount(admin_client, part_paid):
    ok(agree(admin_client, "PATCH", part_paid, json={"amount_due": "30", "amount_paid": "30"}))
    assert money("LIC-1") == ("paid", 3000, 3000, True)


def test_the_question_says_that_a_lower_amount_settles_the_bill(admin_client, part_paid):
    asked = question(upload(admin_client, URL, f"{HEAD}LIC-1,license,Pat Payer,40\n"))
    assert asked["title"] == "Change 1 bill that you already have?"
    assert asked["because"][0].endswith("Amount due: $100.00 → $40.00; Status: Partly paid → Paid")


@pytest.mark.parametrize(("status", "said"), [
    ("waived", "waived"), ("refunded", "refunded & cancelled"), ("paid", "paid"),
    ("certified_to_tax", "certified to property tax"), ("rolled_over", "rolled over to next statement"),
])
def test_a_closed_bill_is_named_in_the_question_and_the_result(admin_client, status, said):
    """The import left the amount of a waived bill as it was, and counted the bill as updated."""
    for n in (1, 2):
        make_bill(admin_client, bill_type="license", reference_number=f"LIC-{n}")
    sql("UPDATE municipal_bills SET payment_status = %s WHERE reference_number = 'LIC-1'", status)
    text = f"{HEAD}LIC-1,license,New Name,5\nLIC-2,license,New Name,100\n,license,Pat,lots\n"
    why = f"Bill is already {said} and was not changed"
    asked = question(upload(admin_client, URL, text))
    assert asked["title"] == "Change 1 bill that you already have?"
    assert asked["because"][-2:] == [f"Row 2, LIC-1: {why}.", "Row 4, Pat: Invalid amount_due: Enter a dollar amount, such as $1,234.50."]
    done = ok(upload_confirmed(admin_client, URL, text))
    assert (done["updated"], done["skipped"], done["errors"][0]) == (1, 2, {"row": 2, "reference_number": "LIC-1", "error": why})
    kept = bill("LIC-1")
    assert (kept["payment_status"], kept["amount_due_cents"], kept["payer_name"]) == (status, 10000, "Pat Payer")


@pytest.mark.parametrize(("status", "changed"), [("unpaid", True), ("partial", True), ("waived", False), ("paid", False)])
def test_a_bill_closed_since_it_was_looked_up_is_not_written_over(admin_client, status, changed):
    """One that somebody added under the same number, and closed, after the file's row was looked up."""
    from app.db import pool

    make_bill(admin_client, bill_type="license", reference_number="LIC-1")
    sql("UPDATE municipal_bills SET payment_status = %s", status)
    values = {column: "" for column in ("account_number", "payer_email", "service_address", "description")} | {
        "due_date": None, "reference_number": "LIC-1", "bill_type": "license", "payer_name": "New Name", "amount_due_cents": 500, "created_by": "admin", "payment_status": "unpaid"}
    with pool.connection() as conn:
        assert bool(upsert_open_bill(conn, values)) is changed
    assert (bill("LIC-1")["payer_name"] == "New Name") is changed


def test_the_question_names_twenty_rows_that_are_left_out(admin_client):
    make_bill(admin_client, bill_type="license", reference_number="LIC-1")
    for wrong, last in ((20, "Row 22, no number: "), (21, "1 more row will be left out.")):
        rows = "LIC-1,license,New Name,100\n" + ",license,,lots\n" * wrong
        because = question(upload(admin_client, URL, HEAD + rows))["because"]
        assert len(because) == 1 + min(wrong, 20) + (wrong > 20) and because[-1].startswith(last)


@pytest.fixture()
def late(admin_client):
    """A bill of $60 with a late fee of $5."""
    made = make_bill(admin_client, bill_type="license", reference_number="LIC-1", amount_due="60", due_date=day(-60), payer_email="pat@example.com")
    ok(agree(admin_client, "POST", "/api/payments/bills/apply-late-fees", json={"bill_type": "license", "flat_fee": "5"}))
    return made


def late_row(late, amount):
    columns = ("payer_name", "payer_email", "service_address", "description", "due_date")
    return f"reference_number,bill_type,{','.join(columns)},amount_due\nLIC-1,license,{','.join(late[c] for c in columns)},{amount}\n"


def test_the_same_file_again_leaves_a_late_fee_on_the_bill(admin_client, late, sent):
    sent.clear()
    assert ok(upload(admin_client, URL, late_row(late, 60), send_emails="true"))["updated"] == 1  # without a question
    assert (money("LIC-1"), sent) == (("unpaid", 6500, 0, False), [])


def test_a_new_amount_goes_under_the_late_fee_and_both_are_named(admin_client, late):
    asked = question(upload(admin_client, URL, late_row(late, 70)))
    assert asked["because"] == [
        "Row 2, LIC-1: Amount due: $65.00 ($60.00 and a late fee of $5.00) → $75.00 ($70.00 and a late fee of $5.00)"]
    ok(upload_confirmed(admin_client, URL, late_row(late, 70)))
    assert money("LIC-1") == ("unpaid", 7500, 0, False)
    assert bill("LIC-1")["late_fee_applied"]


def test_a_payment_is_compared_with_the_amount_and_the_late_fee_together(admin_client, late):
    ok(admin_client.post(f"/api/payments/bills/{late['id']}/record-payment", json={"payment_amount": "50"}))
    assert ok(upload(admin_client, URL, late_row(late, 60)))["errors"] == []
    assert "$50.00 was already paid" in ok(upload(admin_client, URL, late_row(late, "44.99")))["errors"][0]["error"]
    ok(upload_confirmed(admin_client, URL, late_row(late, 45)))
    assert money("LIC-1") == ("paid", 5000, 5000, True)
