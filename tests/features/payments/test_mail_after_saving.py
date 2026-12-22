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

"""Billing mail goes out after the bills are saved, so a slow mail server never keeps the database waiting."""

import pytest

from tests.support.payments import make_bill, ok, sql

OPEN = "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND state LIKE 'idle in transaction%'"


@pytest.fixture()
def mail(monkeypatch):
    """For each message, how many transactions were open when it was sent."""
    import psycopg
    from app.db import conninfo

    open_then = []

    def send(*_, **__):
        with psycopg.connect(conninfo(), autocommit=True) as conn:
            open_then.append(conn.execute(OPEN).fetchone()[0])
        return 1

    monkeypatch.setattr("app.integrations.send_direct_email", send)
    return open_then


def test_imported_bills(admin_client, mail):
    rows = "reference_number,bill_type,payer_name,payer_email,amount_due\nC-1,citation,Pat,pat@example.com,10\nC-2,citation,Sam,sam@example.com,10"
    ok(admin_client.post("/api/payments/bills/import-csv", data={"send_emails": "true"}, files={"file": ("b.csv", rows, "text/csv")}))
    assert mail == [0, 0]


def test_late_fees_staff_apply(admin_client, mail):
    make_bill(admin_client, payer_email="pat@example.com", due_date="2020-01-01")
    ok(admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "5.00", "send_emails": True}))
    assert mail == [0]


def test_the_daily_late_fees_and_reminders(admin_client, mail):
    from app.payments.bills import run_daily_late_fees_and_delinquency

    make_bill(admin_client, payer_email="pat@example.com", due_date="2020-01-01")
    sql("INSERT INTO billing_automation_settings (id, auto_late_fees_enabled, send_emails) VALUES (1, TRUE, TRUE) "
        "ON CONFLICT (id) DO UPDATE SET auto_late_fees_enabled = TRUE, send_emails = TRUE")
    done = run_daily_late_fees_and_delinquency()
    assert (done["late_fee_emails"], done["delinquency_notices"]) == (1, 1)
    assert mail == [0, 0]
