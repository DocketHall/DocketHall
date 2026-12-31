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

"""What only citations and utility statements have moves to tables of their own, and a utility bill gets its account."""
from datetime import date

import pytest
from app.db import pool
from app.migrations import MIGRATIONS
from app.modules.utilities.schema import MIGRATIONS as OF_UTILITIES
from app.payments.bill_queries import BILL_COLS
from psycopg.types.json import Jsonb

from tests.support.payments import make_account, make_bill, ok, sql, stored_bill, uid

CHANGE = next(change for change in MIGRATIONS if change.name == "bills_by_type")
ACCOUNTS = next(change for change in OF_UTILITIES if change.name == "bills_know_their_account")


@pytest.fixture()
def before(admin_client):
    """A connection to a city whose bills still hold everything. Nothing is kept."""
    with pool.connection() as conn:
        conn.execute("DROP TABLE citation_bills, utility_statements")
        for column in ("utility_account_id", "last_notice_on", "waived_on_revocation"):
            conn.execute(f"ALTER TABLE municipal_bills DROP COLUMN {column}")
        CHANGE.make_way(conn)
        yield conn
        conn.rollback()


def add(conn, kind="utility", **values) -> int:
    values = {"reference_number": f"B-{uid()}", "bill_type": kind, "amount_due_cents": 1000} | values
    return conn.execute(
        f"INSERT INTO municipal_bills ({', '.join(values)}) VALUES ({', '.join(['%s'] * len(values))}) RETURNING id",
        [Jsonb(value) if isinstance(value, dict) else value for value in values.values()],
    ).fetchone()[0]


def read(conn, bill_id):
    return conn.execute(f"SELECT {BILL_COLS}, waived_on_revocation FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()


def test_a_citation_keeps_its_fine_and_its_contest(before):
    contested = add(before, "citation", statement_meta={"citation_fine_cents": 2500}, dispute_status="contested",
                    dispute_notes="Not mine", dispute_contact_email="pat@example.com", dispute_contact_phone="555-0100")
    plain = add(before, "citation")
    upheld = add(before, "citation", dispute_status="upheld")  # with nothing else to keep
    CHANGE.apply(before)
    assert read(before, upheld)["dispute_status"] == "upheld"
    bill = read(before, contested)
    assert [bill[name] for name in ("citation_fine_cents", "dispute_status", "dispute_notes", "dispute_contact_email", "dispute_contact_phone")] == [
        2500, "contested", "Not mine", "pat@example.com", "555-0100"]
    assert bill["statement_meta"] == {}
    assert (read(before, plain)["dispute_status"], read(before, plain)["citation_fine_cents"]) == ("", None)
    assert before.execute("SELECT count(*) FROM citation_bills").fetchone()[0] == 2
    assert before.execute("SELECT count(*) FROM utility_statements").fetchone()[0] == 0


def test_a_statement_keeps_what_it_shows_and_what_it_carried(before):
    new = add(before, statement_meta={"cycle": "Q4", "batch_id": "B-1", "credit_given_cents": 300,
                                      "brought_forward": {"account": "W-1", "debt": 700, "credit": 0, "off": 100}},
              mail_provider="lob", mail_job_id="ltr_1", mail_status="mailed", mailed_at="2026-11-02T12:00:00Z")
    old = add(before, statement_meta={"rolled_into": new})
    lost = add(before, statement_meta={"rolled_into": 999999999})  # the later statement was deleted
    CHANGE.apply(before)
    bill = read(before, new)
    assert bill["statement_meta"] == {"cycle": "Q4"}
    assert [bill[name] for name in ("batch_id", "credit_given_cents", "carried_debt_cents", "carried_credit_cents", "carried_off_cents")] == [
        "B-1", 300, 700, 0, 100]
    assert [bill[name] for name in ("mail_provider", "mail_job_id", "mail_status")] == ["lob", "ltr_1", "mailed"]
    assert bill["mailed_at"].date() == date(2026, 11, 2)
    assert (read(before, old)["rolled_into"], read(before, lost)["rolled_into"]) == (new, None)
    assert read(before, old)["carried_debt_cents"] is None  # one from before that was kept


def test_any_bill_keeps_its_last_notice_and_that_a_revocation_waived_it(before):
    told = add(before, "license", statement_meta={"last_delinquency_notice_date": "2026-11-05"})
    revoked = add(before, "license", payment_status="waived", statement_meta={"waived_on_revocation": True})
    never = add(before, "license", statement_meta={"last_delinquency_notice_date": ""})
    CHANGE.apply(before)
    assert read(before, never)["last_notice_on"] is None
    assert (read(before, told)["last_notice_on"], read(before, told)["waived_on_revocation"]) == (date(2026, 11, 5), False)
    assert (read(before, revoked)["last_notice_on"], read(before, revoked)["waived_on_revocation"]) == (None, True)
    assert before.execute("SELECT count(*) FROM utility_statements").fetchone()[0] == 0


def test_doing_it_again_changes_nothing(before):
    bill = add(before, "citation", dispute_status="upheld")
    CHANGE.apply(before)
    CHANGE.apply(before)
    assert read(before, bill)["dispute_status"] == "upheld"


def test_each_utility_bill_gets_the_account_with_its_number(admin_client, before):
    account = before.execute("INSERT INTO utility_accounts (account_number, customer_name) VALUES ('W-7', 'Pat') RETURNING id").fetchone()[0]
    mine = add(before, account_number=" w-7 ", statement_meta={"brought_forward": {"account": "W-7", "debt": 0, "credit": 0, "off": 0}})
    nobodys, fine = add(before, account_number="W-8"), add(before, "citation", account_number="W-7")
    CHANGE.apply(before)
    ACCOUNTS.apply(before)
    assert [read(before, bill)["utility_account_id"] for bill in (mine, nobodys, fine)] == [account, None, None]
    assert read(before, mine)["carried_from"] == account


def test_a_new_account_takes_over_the_bills_with_its_number(admin_client):
    bill = make_bill(admin_client, bill_type="utility", account_number="w-9")
    other = make_bill(admin_client, bill_type="utility", account_number="W-10")
    fine = make_bill(admin_client, account_number="W-9")
    assert stored_bill(bill["id"])["utility_account_id"] is None
    made = make_account(admin_client, "W-9")
    assert [stored_bill(b["id"])["utility_account_id"] for b in (bill, other, fine)] == [made["id"], None, None]


def test_a_bill_follows_the_number_that_staff_correct(admin_client):
    first, second = make_account(admin_client, "W-1"), make_account(admin_client, "W-2")
    bill = make_bill(admin_client, bill_type="utility", account_number="W-1")
    url = f"/api/payments/bills/{bill['id']}"
    assert stored_bill(bill["id"])["utility_account_id"] == first["id"]
    ok(admin_client.patch(url, json={"account_number": "w-2"}))
    assert stored_bill(bill["id"])["utility_account_id"] == second["id"]
    ok(admin_client.patch(url, json={"account_number": "W-3"}))
    assert stored_bill(bill["id"])["utility_account_id"] is None


def test_a_deleted_bill_takes_its_parts_along(admin_client):
    bill = make_bill(admin_client, bill_type="utility")
    sql("INSERT INTO utility_statements (bill_id) VALUES (%s)", bill["id"])
    sql("DELETE FROM municipal_bills WHERE id = %s", bill["id"])
    assert sql("SELECT count(*) FROM utility_statements")[0] == 0


def test_only_a_backup_of_bills_may_still_have_the_columns_that_moved():
    assert "dispute_status" in CHANGE.older_columns("municipal_bills")
    assert CHANGE.older_columns("permits") == []


def test_a_city_that_is_done_is_left_alone_while_another_still_has_the_old_columns(api_client):
    with pool.connection() as conn:
        conn.execute("CREATE SCHEMA not_done_yet")
        conn.execute("CREATE TABLE not_done_yet.municipal_bills (statement_meta JSONB)")
        CHANGE.apply(conn)
        assert conn.execute("SELECT count(*) FROM citation_bills").fetchone()[0] == 0
        conn.rollback()
