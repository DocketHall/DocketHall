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

"""Billing mail is saved with the change it reports: neither is kept without the other, and nothing leaves first."""

import pytest

from tests.support.outbox import mail_settings
from tests.support.payments import make_bill, ok, sql
from tests.support.questions import agree

ROWS = ("reference_number,bill_type,payer_name,payer_email,amount_due\n"
        "C-1,citation,Pat,pat@example.com,10\nC-2,citation,Sam,sam@example.com,10")


@pytest.fixture()
def mail(api_client, monkeypatch):
    """Working mail settings. Returns what reached the mail server."""
    sent = []
    mail_settings()
    monkeypatch.setattr("app.messages.mail_server.send_smtp_mail", lambda *args, **_: sent.append(args))
    return sent


def waiting():
    return sql("SELECT count(*) FROM core_outbox")[0]


def cannot_save(*_, **__):
    raise RuntimeError("cannot save the message")


def import_bills(admin):
    return agree(admin, "POST", "/api/payments/bills/import-csv", data={"send_emails": "true"},
                      files={"file": ("b.csv", ROWS, "text/csv")})


def test_imported_bills(admin_client, mail):
    ok(import_bills(admin_client))
    assert waiting() == 2 and mail == []


def test_no_bill_is_imported_if_its_mail_cannot_be_saved(admin_client, mail, monkeypatch):
    monkeypatch.setattr("app.messages.outbox.enqueue", cannot_save)
    with pytest.raises(RuntimeError):
        import_bills(admin_client)
    assert sql("SELECT count(*) FROM municipal_bills")[0] == 0


def apply_fees(admin):
    return agree(admin, "POST", "/api/payments/bills/apply-late-fees",
                      json={"bill_type": "citation", "flat_fee": "5.00", "send_emails": True})


def test_late_fees_staff_apply(admin_client, mail):
    make_bill(admin_client, payer_email="pat@example.com", due_date="2020-01-01")
    sql("DELETE FROM core_outbox")  # entering the bill emailed it
    ok(apply_fees(admin_client))
    assert waiting() == 1 and mail == []


def test_no_fee_is_charged_if_its_mail_cannot_be_saved(admin_client, mail, monkeypatch):
    bill = make_bill(admin_client, payer_email="pat@example.com", due_date="2020-01-01")
    monkeypatch.setattr("app.messages.outbox.enqueue", cannot_save)
    with pytest.raises(RuntimeError):
        apply_fees(admin_client)
    assert sql("SELECT late_fee_applied FROM municipal_bills WHERE id = %s", bill["id"])[0] is False


def test_the_daily_late_fees_and_reminders(admin_client, mail):
    from app.payments.late_fees import run_daily_late_fees_and_delinquency

    make_bill(admin_client, payer_email="pat@example.com", due_date="2020-01-01")
    sql("DELETE FROM core_outbox")  # entering the bill emailed it
    sql("INSERT INTO billing_automation_settings (id, auto_late_fees_enabled, send_emails) VALUES (1, TRUE, TRUE) "
        "ON CONFLICT (id) DO UPDATE SET auto_late_fees_enabled = TRUE, send_emails = TRUE")
    done = run_daily_late_fees_and_delinquency()
    # The late fee notice counts as the overdue notice, so one bill does not get both.
    assert (done["late_fee_emails"], done["delinquency_notices"]) == (1, 0)
    assert waiting() == 1 and mail == []
