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
"""A statement that nobody has sent yet gets no late fee and no reminder."""

from datetime import UTC, datetime

import pytest
from app.payments import late_fees

from tests.support.days import day
from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import make_bill, ok, set_on_bill, sql
from tests.support.questions import agree, question as asked

BY_HAND = "/api/utilities/apply-late-fees"
AUTOMATIC = "/api/payments/automation-settings"
SETTINGS = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", "delinquency_notice_days": 15}


@pytest.fixture(autouse=True)
def city(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15, "late_fee_grace_days": 10}))
    mail_settings()


def statement(admin, days=60, email="pat@example.com"):
    """One that was due `days` ago. With an address, it waits for staff to email it."""
    return make_bill(admin, bill_type="utility", due_date=day(-days), payer_email=email)


def charged(*bills):
    return [sql("SELECT late_fee_applied FROM municipal_bills WHERE id = %s", bill["id"])[0] for bill in bills]


def told(word):
    return [to for to, subject, _ in waiting_mail() if word in subject]


def mailed(bill, status):
    set_on_bill(bill["id"], mailed_at=datetime.now(UTC), mail_job_id="ltr_1", mail_status=status)


def by_hand(admin):
    return ok(agree(admin, "POST", BY_HAND))


def daily(admin):
    ok(agree(admin, "PUT", AUTOMATIC, json=SETTINGS))
    return late_fees.run_daily_late_fees_and_delinquency()


@pytest.mark.parametrize("run", [by_hand, daily])
def test_only_statements_that_went_out_are_charged(admin_client, run):
    waiting, cancelled = statement(admin_client), statement(admin_client)
    on_paper, no_address = statement(admin_client), statement(admin_client, email="")
    mailed(cancelled, "canceled")
    mailed(on_paper, "delivered")
    run(admin_client)
    assert charged(waiting, cancelled, on_paper, no_address) == [False, False, True, True]


@pytest.mark.parametrize("run", [by_hand, daily])
def test_without_outgoing_email_nothing_is_held_back(admin_client, monkeypatch, run):
    """Nobody could ever email these, so they would never get a late fee."""
    monkeypatch.setattr("app.messages.mail.is_set_up", lambda _conn: False)
    waiting, no_address = statement(admin_client), statement(admin_client, email="")
    because = asked(admin_client.post(BY_HAND))["because"]
    assert "2 overdue bills" in because[0] and not any("left out" in line for line in because)
    run(admin_client)
    assert charged(waiting, no_address) == [True, True]


@pytest.mark.parametrize(("mail_on", "reminded"), [(True, []), (False, ["pat@example.com"])])
def test_a_reminder_is_held_back_only_while_the_statement_can_be_emailed(admin_client, monkeypatch, mail_on, reminded):
    monkeypatch.setattr("app.messages.mail.is_set_up", lambda _conn: mail_on)
    asked_for = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *_a, **_k: asked_for.extend(to))
    statement(admin_client)
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE")
    daily(admin_client)
    assert asked_for == reminded


def test_no_reminder_goes_out_before_the_statement(admin_client):
    waiting, on_paper = statement(admin_client), statement(admin_client, email="sam@example.com")
    mailed(on_paper, "mailed")
    # Its late fee would be the reminder.
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE")
    assert daily(admin_client)["delinquency_notices"] == 1
    assert len(told("Delinquency Notice")) == 1 and "sam@example.com" in str(told("Delinquency Notice"))
    ok(agree(admin_client, "POST", f"/api/utilities/bills/{waiting['id']}/email"))
    assert daily(admin_client)["delinquency_notices"] == 1
    assert "pat@example.com" in str(told("Delinquency Notice"))


def test_the_question_counts_what_is_charged_and_what_is_left_out(admin_client):
    statement(admin_client, email="")
    statement(admin_client)
    statement(admin_client, days=5)  # within the days of grace
    for res in (admin_client.post(BY_HAND), admin_client.put(AUTOMATIC, json=SETTINGS)):
        because = asked(res)["because"]
        assert "adds late fees of $15.00 in total to 1 overdue bill." in because[0]
        assert because[1] == "1 overdue statement is left out until emailed to the customer."
    statement(admin_client)
    assert asked(admin_client.post(BY_HAND))["because"][1] == "2 overdue statements are left out until emailed to the customer."
    assert by_hand(admin_client)["applied"] == 1


def test_when_every_overdue_statement_is_left_out_the_answer_says_so(admin_client):
    assert ok(admin_client.post(BY_HAND)) == {"applied": 0, "emailed": 0, "left_out": ""}
    statement(admin_client)
    left_out = "1 overdue statement is left out until emailed to the customer."
    assert ok(admin_client.post(BY_HAND)) == {"applied": 0, "emailed": 0, "left_out": left_out}
    general = {"bill_type": "utility", "flat_fee": "15"}
    assert ok(admin_client.post("/api/payments/bills/apply-late-fees", json=general))["left_out"] == left_out


@pytest.mark.parametrize(("days", "fee"), [(60, True), (5, False)])
def test_a_statement_sent_late_is_charged_from_its_due_date_and_the_grace_period(admin_client, days, fee):
    late = statement(admin_client, days=days)
    url = f"/api/utilities/bills/{late['id']}/email"
    question = asked(admin_client.post(url))
    assert (question["title"], question["button"]) == ("Email 1 customer that their statement is ready?", "Email customer")
    assert question["because"] == [
        "1 statement is past due already. Until the email goes out, no late fee or reminder follows.", "An email cannot be taken back."]
    ok(agree(admin_client, "POST", url))
    by_hand(admin_client)
    assert charged(late) == [fee]


def test_a_batch_says_how_many_of_its_statements_are_past_due(admin_client):
    bills = [statement(admin_client), statement(admin_client), statement(admin_client, days=0), statement(admin_client, days=-20)]
    for bill in bills:
        set_on_bill(bill["id"], batch_id="B-1")
    question = asked(admin_client.post("/api/utilities/batches/B-1/email"))
    assert question["button"] == "Email customers"
    assert question["because"] == [
        "These are the statements of batch B-1 that nobody was emailed about yet.",
        "2 statements are past due already. Until the email goes out, no late fee or reminder follows.", "An email cannot be taken back."]
    ok(admin_client.post(f"/api/utilities/bills/{bills[3]['id']}/email"))  # not due yet, and one customer: no question
