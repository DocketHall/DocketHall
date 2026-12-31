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
"""Importing utility statements from a spreadsheet of meter readings."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.support.payments import account, make_account, ok, sql, upload_confirmed
from tests.support.questions import agree
from tests.support.waiting import blocked_sessions, wait_until

URL = "/api/utilities/import-csv"


def test_the_template_uses_dates_that_the_import_accepts(admin_client):
    template = admin_client.get("/api/utilities/csv-template").text
    assert "2027-01-05" in template
    assert "01/05/2027" not in template


@pytest.mark.parametrize(("column", "value", "reason"), [
    ("customer_email", "not-an-address", "Invalid customer_email"),
    ("customer_email", "pat@example.com\nBcc: all@example.com", "Invalid customer_email"),
    ("previous_balance", "NaN", "expected an amount"),
    ("cur_read", "Infinity", "Invalid numeric value"),
    ("payments", "1e12", "expected an amount"),
    ("previous_balance", "1,23", "expected an amount"),
    ("adjustments", "1000000000.01", "too large"),
    ("payments", "20", "cannot be negative"),
    ("payments", "12.O0", 'Invalid payments "12.O0"; expected an amount'),
    ("cur_read", "1O5400", 'Invalid cur_read "1O5400"; expected a number'),
    ("total_consumption", "x" * 41, f'Invalid total_consumption "{"x" * 40}"; expected a number'),
])
def test_a_bad_row_is_reported_and_the_others_are_saved(admin_client, column, value, reason):
    data = ok(upload_confirmed(admin_client, URL, f'account_number,customer_name,{column}\nBAD-1,Pat,"{value}"\nGOOD-1,Pat,\n'), 201)
    assert [b["account_number"] for b in data["bills"]] == ["GOOD-1"]
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(2, "BAD-1")]
    assert reason in data["errors"][0]["error"]
    assert sql("SELECT count(*) FROM utility_accounts WHERE account_number = 'BAD-1'")[0] == 0


def test_an_account_stored_in_small_letters_is_updated_not_doubled(admin_client):
    old = make_account(admin_client, "ELM-1", customer_email="pat@example.com")
    sql("UPDATE utility_accounts SET account_number = 'elm-1' WHERE id = %s", old["id"])
    ok(upload_confirmed(admin_client, URL, "account_number,customer_name,previous_balance\nELM-1,New Name,12.50\n"), 201)
    assert sql("SELECT count(*) FROM utility_accounts WHERE UPPER(account_number) = 'ELM-1'")[0] == 1
    after = account(old["id"])
    assert (after["customer_name"], after["customer_email"], after["previous_balance"]) == ("New Name", "pat@example.com", 12.5)


def test_an_import_over_the_row_limit_saves_nothing(admin_client, monkeypatch):
    monkeypatch.setattr("app.answers.csv_utils.MAX_UPLOAD_ROWS", 1)
    res = upload_confirmed(admin_client, URL, "account_number,customer_name\nROW-1,Pat\nROW-2,Pat\n")
    assert res.status_code == 400
    assert sql("SELECT count(*) FROM utility_accounts WHERE account_number LIKE 'ROW-%%'")[0] == 0


def test_a_file_over_the_size_limit_is_refused(admin_client):
    assert upload_confirmed(admin_client, URL, ("x" * 99 + "\n") * 52_429).status_code == 413


def test_demo_sites_import_nothing(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert upload_confirmed(admin_client, URL, "account_number,customer_name\nROW-1,Pat\n").status_code == 403


@pytest.mark.parametrize("text", ["1234.50", "$1,234.50", ""])
def test_amounts_may_be_written_with_a_currency_sign_or_left_out(text):
    from app.modules.utilities import imports as utility_imports

    assert utility_imports._amount_field({"amt": text}, "amt") == (123450 if text else 0)
    assert utility_imports._amount_field({"amt": "1,000,000,000.00"}, "amt") == 100_000_000_000  # the most there may be


READINGS = "account_number,customer_name,meter_id,service_period_from,service_period_to,billing_date,due_date,prev_read,cur_read\n"
SPRING = "W-1,Pat,M-1,2099-01-01,2099-03-31,,,1000,2000\n"


@pytest.fixture()
def rates(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"water_rate_per_unit": 5, "sewer_rate_per_unit": 4}))


def read_meters(admin, *rows):
    return ok(upload_confirmed(admin, URL, READINGS + "".join(rows)), 201)


def test_the_same_file_twice_bills_once(admin_client, rates):
    first = read_meters(admin_client, SPRING)
    owed = sql("SELECT previous_balance_cents FROM utility_accounts WHERE account_number = 'W-1'")[0]
    again = read_meters(admin_client, SPRING)
    assert (first["created_count"], again["created_count"]) == (1, 0)
    assert again["errors"] == [{"row": 2, "account_number": "W-1", "error": (
        f"Not billed again: bill {first['bills'][0]['reference_number']} already covers this usage for 2099-01-01 to 2099-03-31. "
        "To replace that bill, delete or waive it first.")}]
    assert sql("SELECT previous_balance_cents FROM utility_accounts WHERE account_number = 'W-1'")[0] == owed == 900
    assert sql("SELECT count(*) FROM municipal_bills WHERE payment_status = 'unpaid'")[0] == 1


def test_a_row_listed_twice_in_one_file_is_billed_once(admin_client, rates):
    done = read_meters(admin_client, SPRING, SPRING.lower(), SPRING.replace("W-1", "W-2"))
    assert [b["account_number"] for b in done["bills"]] == ["W-1", "W-2"]
    assert [e["row"] for e in done["errors"]] == [3]


@pytest.mark.parametrize(("start", "end", "meter", "billed"), [
    ("2099-03-31", "2099-06-30", "M-1", True),   # starts on the day the last one ended
    ("2099-04-01", "2099-06-30", "M-1", True),
    ("2098-10-01", "2099-01-01", "M-1", True),   # an earlier period, sent late
    ("2099-03-30", "2099-06-30", "M-1", False),
    ("2098-10-01", "2099-01-02", "M-1", False),
    ("1/1/2099", "3/31/99", "M-1", False),       # the same days, written another way
    ("2099-02-01", "2099-02-28", "M-1", False),
    ("", "2099-03-31", "M-1", False),
    ("2099-03-31", "", "M-1", False),
    ("", "2099-02-01", "m-1", False),
    ("2099-01-01", "2099-03-31", "", False),     # no meter named
    ("2099-01-01", "2099-03-31", "M-2", True),   # a second meter on the account
])
def test_only_usage_that_was_not_billed_yet_is_billed(admin_client, rates, start, end, meter, billed):
    read_meters(admin_client, SPRING)
    done = read_meters(admin_client, f"w-1,Pat,{meter},{start},{end},,,2000,3000\n")
    assert (done["created_count"], len(done["errors"])) == ((1, 0) if billed else (0, 1))


@pytest.mark.parametrize("remove", ["waive", "delete"])
def test_usage_can_be_billed_again_once_its_bill_is_gone(admin_client, rates, remove):
    bill = f"/api/payments/bills/{read_meters(admin_client, SPRING)['bills'][0]['id']}"
    ok(agree(admin_client, "DELETE", bill) if remove == "delete" else agree(admin_client, "PATCH", bill, json={"payment_status": "waived"}))
    assert read_meters(admin_client, SPRING)["created_count"] == 1


@pytest.mark.parametrize("status", ["paid", "rolled_over", "certified_to_tax", "partial"])
def test_a_settled_bill_still_covers_its_usage(admin_client, rates, status):
    read_meters(admin_client, SPRING)
    sql("UPDATE municipal_bills SET payment_status = %s", status)
    assert read_meters(admin_client, SPRING)["created_count"] == 0


@pytest.mark.parametrize(("again", "billed"), [
    ("W-1,Pat,,,,2099-04-01,2099-05-01,1000,2000\n", False),
    ("W-1,Pat,,,,2099-04-01,2099-06-01,1000,2000\n", True),
    ("W-1,Pat,,,,2099-07-01,2099-05-01,1000,2000\n", True),
    ("W-1,Pat,,,,2099-04-01,2099-05-01,2000,3000\n", True),
])
def test_rows_without_service_dates_are_told_apart_by_the_rest(admin_client, rates, again, billed):
    read_meters(admin_client, "W-1,Pat,,,,2099-04-01,2099-05-01,1000,2000\n")
    done = read_meters(admin_client, again)
    assert done["created_count"] == billed
    if not billed:
        assert "already covers this usage. To replace" in done["errors"][0]["error"]


def test_rows_that_say_nothing_about_when_are_all_billed(admin_client, rates):
    row = "W-1,Pat,,,,,,,\n"
    assert [read_meters(admin_client, row)["created_count"] for _ in range(2)] == [1, 1]


def test_the_dates_of_the_readings_count_when_no_period_is_given(admin_client, rates):
    head = "account_number,customer_name,meter_id,prev_date,cur_date,prev_read,cur_read\n"
    for expected in (1, 0):
        done = ok(upload_confirmed(admin_client, URL, f"{head}W-1,Pat,M-1,2099-01-01,2099-03-31,1000,2000\n"), 201)
        assert done["created_count"] == expected


def test_a_statement_made_one_at_a_time_covers_its_readings(admin_client, rates):
    made = make_account(admin_client, "W-1")
    ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={"account_id": made["id"], "meter_readings": [
        {"meter_id": "M-8", "prev_read": 1, "cur_read": 2, "prev_date": "2/1/2099", "cur_date": "2/28/2099"},
        {"meter_id": "M-1", "prev_read": 1, "cur_read": 2, "prev_date": "1/1/2099", "cur_date": "3/31/2099"}]}), 201)
    march = SPRING.replace("2099-01-01", "2099-03-01")
    january = SPRING.replace("2099-03-31", "2099-01-20")
    done = read_meters(admin_client, march, january, SPRING.replace("M-1", "M-7"))
    assert [e["row"] for e in done["errors"]] == [2, 3] and done["created_count"] == 1


def test_free_text_on_an_older_statement_stops_no_upload(admin_client, rates):
    made = make_account(admin_client, "W-1")
    ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "service_period_from": "2099-01-01", "total_consumption": 1000}), 201)
    sql("UPDATE utility_statements SET statement_meta = statement_meta || '{\"service_period\": \"From: last spring To: \"}'")
    assert read_meters(admin_client, SPRING)["created_count"] == 1


@pytest.mark.parametrize(("start", "end", "error"), [
    ("someday", "2099-03-31", "Invalid service dates; expected YYYY-MM-DD or MM/DD/YYYY"),
    ("2099-04-01", "2099-03-31", "The service period ends before it starts"),
])
def test_service_dates_must_make_sense(admin_client, rates, start, end, error):
    done = read_meters(admin_client, f"W-1,Pat,M-1,{start},{end},,,1000,2000\n")
    assert [e["error"] for e in done["errors"]] == [error] and done["created_count"] == 0


def test_two_uploads_at_the_same_moment_bill_a_new_account_once(admin_client, rates):
    from app.db import pool

    with ThreadPoolExecutor(2) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(current_schema() || ':utility_import'))")
            jobs = [threads.submit(read_meters, admin_client, SPRING) for _ in range(2)]
            wait_until(lambda: blocked_sessions() == 2, "the uploads did not wait")
        assert sorted(job.result()["created_count"] for job in jobs) == [0, 1]


@pytest.mark.parametrize(("city", "state", "zip_code", "reason"), [
    ("Oakridge", "", "", "Fill in mailing_city, mailing_state and mailing_zip together"),
    ("", "MN", "55000", "Fill in mailing_city, mailing_state and mailing_zip together"),
    ("Oakridge", "MN", "", "Fill in mailing_city, mailing_state and mailing_zip together"),
    ("Oakridge", "Minn", "55000", "Invalid mailing_state"),
    ("Oakridge", "MN", "2134", "Invalid mailing_zip"),
    ("Oakridge", "MN", "55000-12", "Invalid mailing_zip"),
])
def test_an_address_that_no_letter_could_use_is_reported(admin_client, city, state, zip_code, reason):
    data = ok(upload_confirmed(admin_client, URL, "account_number,customer_name,mailing_city,mailing_state,mailing_zip\n"
                     f"BAD-2,Pat,{city},{state},{zip_code}\nGOOD-2,Pat,Oakridge,MN,55000\n"), 201)
    assert [b["account_number"] for b in data["bills"]] == ["GOOD-2"]
    assert [e["account_number"] for e in data["errors"]] == ["BAD-2"] and reason in data["errors"][0]["error"]


def test_every_row_of_the_template_can_be_imported(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"water_rate_per_unit": 1, "sewer_rate_per_unit": 1}))
    data = ok(upload_confirmed(admin_client, URL, admin_client.get("/api/utilities/csv-template").text), 201)
    assert (data["created_count"], data["errors"]) == (2, [])
    kept = [[b["statement_meta"][f"mailing_{part}"] for part in ("address_line2", "city", "state", "zip")] for b in data["bills"]]
    assert kept == [["", "OAKDALE", "MN", "55000"], ["APT 4", "OAKDALE", "MN", "55000"]]


@pytest.mark.parametrize(("address", "lines"), [
    (("1 Main St", "Apt 4", "Oakridge", "MN", "55000"), ["1 Main St", "Apt 4", "Oakridge, MN 55000"]),
    (("1 Main St", "", "Oakridge", "MN", "55000"), ["1 Main St", "Oakridge, MN 55000"]),
    (("1 Main St", "Oakridge MN 55000", "Oakridge", "MN", "55000"), ["1 Main St", "Oakridge, MN 55000"]),
    (("1 Main St", "Oakridge, MN 55000", "", "", ""), ["1 Main St", "Oakridge, MN 55000"]),
    (("1 Main St", "Apt 4", "Oakridge", "", "55000"), ["1 Main St", "Apt 4"]),
    (("1 Main St", "Apt 4", "", "MN", "55000"), ["1 Main St", "Apt 4"]),
    (("1 Main St", "Apt 4", "Oakridge", "MN", ""), ["1 Main St", "Apt 4"]),
])
def test_a_printed_statement_shows_the_whole_address_once(address, lines):
    from app.modules.utilities.statement_pdfs import _utility_statement_section_html

    parts = ("address_line1", "address_line2", "city", "state", "zip")
    page = _utility_statement_section_html({
        "amount_due": "$5.00", "payer_name": "Pat Payer", "statement_meta": {f"mailing_{p}": v for p, v in zip(parts, address, strict=True)}})
    assert "<br/>".join(["Pat Payer", *lines]) in page
    assert page.count("Oakridge") == sum("Oakridge" in line for line in lines)
