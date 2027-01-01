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
"""Late fee rules: who is charged, what is refused, and when the emails go out."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from app.values.money import format_cents
from tests.support.days import day
from tests.support.outbox import mail_settings
from tests.support.payments import account, make_account, make_bill, ok, sql, turn_off
from tests.support.questions import agree, question as asked

BILLS = "/api/payments/bills/apply-late-fees"
UTILITIES = "/api/utilities/apply-late-fees"
AUTOMATIC = "/api/payments/automation-settings"


def overdue(admin, bill_type="citation", **over):
    return make_bill(admin, bill_type=bill_type, due_date=day(-60), payer_email="pat@example.com", send_email=True, **over)


def due(bill):
    return format_cents(sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"])[0])


@pytest.fixture()
def sent(admin_client, monkeypatch):
    """Subjects of the emails, each with whether it was saved in the transaction of the change it reports."""
    mails = []

    def send(_to, subject, *_a, conn=None, **_k):
        kind = subject.split(" —")[0]
        if not kind.startswith("New "):  # the notice of each bill made here is not what these tests are about
            mails.append((kind, conn is not None))
        return 1

    mail_settings()

    monkeypatch.setattr("app.messages.mail.send_direct_email", send)
    return mails


def automatic(admin, **over):
    ok(agree(admin, "PUT", AUTOMATIC, json={"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00", **over}))


def test_the_utility_button_charges_only_utility_bills(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    made = make_account(admin_client)
    bills = {t: overdue(admin_client, t) for t in ("citation", "license", "misc")}
    water = overdue(admin_client, "utility", account_number=made["account_number"])
    ok(agree(admin_client, "POST", f"{UTILITIES}?send_emails=false"))
    assert due(water) == "$115.00"
    assert {due(b) for b in bills.values()} == {"$100.00"}
    assert account(made["id"])["previous_balance"] == 115


@pytest.mark.parametrize(("mode", "total"), [("flat", "$102.35"), ("percent", "$105.50"), ("both", "$107.85")])
def test_the_utility_button_follows_the_citys_rule_after_the_grace_period(admin_client, sent, mode, total):
    rule = {"late_fee_mode": mode, "late_fee_flat": 2.35, "late_penalty_pct": 5.5}
    ok(admin_client.put("/api/utilities/settings", json={**rule, "late_fee_grace_days": 90}))
    water = overdue(admin_client, "utility")
    assert ok(admin_client.post(UTILITIES)) == {"applied": 0, "emailed": 0, "left_out": ""}
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_grace_days": 0}))
    asked(admin_client.post(UTILITIES))
    assert (due(water), sent) == ("$100.00", [])
    assert ok(agree(admin_client, "POST", UTILITIES)) == {"applied": 1, "emailed": 1, "left_out": ""}
    assert (due(water), len(sent)) == (total, 1)


def test_automatic_fees_skip_modules_that_are_off(admin_client, sent):
    water, citation = overdue(admin_client, "utility"), overdue(admin_client)
    automatic(admin_client)
    turn_off("utilities")
    from app.payments import late_fees

    late_fees.run_daily_late_fees_and_delinquency()
    assert (due(water), due(citation)) == ("$100.00", "$115.00")


def test_a_fee_is_charged_once(admin_client):
    bill = overdue(admin_client)
    for _ in range(2):
        ok(agree(admin_client, "POST", BILLS, json={"bill_type": "citation", "flat_fee": "10"}))
    assert due(bill) == "$110.00"


@pytest.mark.parametrize("url", [BILLS, UTILITIES])
def test_emails_are_saved_with_the_fee(admin_client, sent, url):
    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "flat", "late_fee_flat": 15}))
    kind = "citation" if url == BILLS else "utility"
    overdue(admin_client, kind)
    ok(agree(admin_client, "POST", url, json={"bill_type": kind, "send_emails": True} if url == BILLS else None))
    assert ("Past-Due Notice & Late Fee", True) in sent
    assert all(saved for _, saved in sent)


def test_daily_notices_are_saved_with_the_changes(admin_client, sent):
    from app.payments import late_fees

    overdue(admin_client)
    charged = overdue(admin_client)
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", charged["id"])
    automatic(admin_client)
    late_fees.run_daily_late_fees_and_delinquency()
    # One each: the bill charged now gets only its late fee notice, the other only the reminder.
    assert sorted(kind for kind, _ in sent) == ["Delinquency Notice", "Past-Due Notice & Late Fee"]
    assert all(saved for _, saved in sent)


def test_a_notice_is_not_repeated_the_next_time(admin_client, sent):
    from app.payments import late_fees

    bill = overdue(admin_client)
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", bill["id"])
    automatic(admin_client)
    assert [late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"] for _ in range(2)] == [1, 0]


def test_an_unpaid_bill_is_reminded_about_again_after_thirty_days(admin_client, sent):
    from app.payments import late_fees

    bill = overdue(admin_client)
    automatic(admin_client)
    reminded = []
    for days in (29, 30):
        sql("UPDATE municipal_bills SET last_notice_on = %s WHERE id = %s",
            day(-days), bill["id"])
        reminded.append(late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"])
    assert reminded == [0, 1]


@pytest.mark.parametrize(("days", "status", "reminders"), [(10, "unpaid", 0), (11, "unpaid", 1), (11, "partial", 1), (60, "paid", 0), (60, "waived", 0)])
def test_reminders_go_out_for_unpaid_bills_once_the_citys_days_have_passed(admin_client, sent, days, status, reminders):
    from app.payments import late_fees

    bill = overdue(admin_client)
    # Already charged, so the run can only remind: a late fee notice would count as the reminder.
    sql("UPDATE municipal_bills SET due_date = %s, payment_status = %s, late_fee_applied = TRUE WHERE id = %s",
        day(-days), status, bill["id"])
    automatic(admin_client, delinquency_notice_days=10)
    assert late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"] == reminders


def test_no_reminders_for_the_bills_of_a_module_that_is_off(admin_client, sent):
    from app.payments import late_fees

    overdue(admin_client, "utility")
    automatic(admin_client)
    turn_off("utilities")
    assert late_fees.run_daily_late_fees_and_delinquency()["delinquency_notices"] == 0


def test_nothing_is_charged_or_sent_while_automatic_fees_are_off(admin_client, sent):
    from app.payments import late_fees

    bill = overdue(admin_client)
    automatic(admin_client, auto_late_fees_enabled=False)
    assert late_fees.run_daily_late_fees_and_delinquency()["enabled"] is False
    assert (due(bill), sent) == ("$100.00", [])


def test_a_bill_being_paid_does_not_hold_up_the_others(admin_client, sent):
    from app.db import pool
    from app.payments import late_fees

    busy, other, charged = overdue(admin_client), overdue(admin_client), overdue(admin_client)
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", charged["id"])
    automatic(admin_client)
    with ThreadPoolExecutor(1) as thread, pool.connection() as conn, conn.transaction():
        conn.execute("SELECT 1 FROM municipal_bills WHERE id = %s FOR UPDATE", (busy["id"],))
        done = thread.submit(late_fees.run_daily_late_fees_and_delinquency).result(timeout=10)
    assert (done["late_fees_applied"], done["delinquency_notices"]) == (1, 1)
    assert (due(busy), due(other)) == ("$100.00", "$115.00")


def test_demo_sites_send_no_late_fee_emails(admin_client, sent, monkeypatch):
    bill = overdue(admin_client, "utility")
    automatic(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post(BILLS, json={"bill_type": "utility", "send_emails": True}).status_code == 403
    assert admin_client.post(UTILITIES).status_code == 403
    from app.payments import late_fees

    assert late_fees.run_daily_late_fees_and_delinquency()["enabled"] is False
    assert (due(bill), sent) == ("$100.00", [])
    ok(agree(admin_client, "POST", f"{UTILITIES}?send_emails=false"))


def test_a_demo_site_can_try_late_fees_that_email_nobody(admin_client, sent, monkeypatch):
    bill = overdue(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    fee = {"bill_type": "citation", "flat_fee": "10"}
    assert ok(agree(admin_client, "POST", BILLS, json=fee))["applied"] == 1
    assert (due(bill), sent) == ("$110.00", [])


def test_utility_late_fees_cannot_be_charged_by_hand_or_daily_while_the_city_has_them_off(admin_client, sent):
    from app.payments import late_fees

    water, citation = overdue(admin_client, "utility"), overdue(admin_client)
    ok(admin_client.patch("/api/modules/admin/utilities", json={"features": {"late_fees": False}}))
    assert admin_client.post(BILLS, json={"bill_type": "utility"}).status_code == 404
    assert admin_client.post(UTILITIES).status_code == 404
    automatic(admin_client)
    late_fees.run_daily_late_fees_and_delinquency()
    assert (due(water), due(citation)) == ("$100.00", "$115.00")


@pytest.mark.parametrize("percent", [-1, 50.1])
def test_an_impossible_percentage_is_refused(admin_client, percent):
    bill = overdue(admin_client)
    fee = {"flat_fee": "0", "percent_fee": percent}
    assert admin_client.post(BILLS, json={"bill_type": "citation", **fee}).status_code == 422
    assert admin_client.put(AUTOMATIC, json=fee).status_code == 422
    assert due(bill) == "$100.00"


@pytest.mark.parametrize("percent", [float("nan"), float("inf")])
def test_a_percentage_must_be_a_real_number(percent):
    from app.payments.late_fees import BillingAutomationIn, LateFeeIn

    for form in (LateFeeIn, BillingAutomationIn):
        with pytest.raises(ValidationError):
            form(bill_type="citation", percent_fee=percent)


def test_bills_without_a_due_date_are_skipped(admin_client, sent):
    from app.payments import late_fees

    bill = overdue(admin_client)
    sql("UPDATE municipal_bills SET due_date = NULL WHERE id = %s", bill["id"])
    automatic(admin_client)
    late_fees.run_daily_late_fees_and_delinquency()
    assert due(bill) == "$100.00"
    assert sql("SELECT last_notice_on FROM municipal_bills WHERE id = %s", bill["id"])[0] is None


@pytest.mark.parametrize(("rule", "total"), [
    ({"late_fee_mode": "percent", "late_penalty_pct": 5}, "$105.00"),
    ({"late_fee_mode": "both", "late_penalty_pct": 5, "late_fee_flat": 2.5}, "$107.50"),
    ({"late_fee_mode": "flat", "late_fee_flat": 2.5, "late_fee_grace_days": 90}, "$100.00"),
])
def test_the_daily_run_charges_utility_bills_the_fee_printed_on_them(admin_client, sent, rule, total):
    from app.payments import late_fees

    ok(admin_client.put("/api/utilities/settings", json={"late_fee_grace_days": 0, **rule}))
    water, citation = overdue(admin_client, "utility"), overdue(admin_client)
    automatic(admin_client)
    late_fees.run_daily_late_fees_and_delinquency()
    assert (due(water), due(citation)) == (total, "$115.00")


def test_automatic_fees_say_what_the_next_daily_run_charges(admin_client, sent):
    from app.payments import late_fees

    ok(admin_client.put("/api/utilities/settings", json={"late_fee_mode": "percent", "late_penalty_pct": 5, "late_fee_grace_days": 0}))
    bills = [overdue(admin_client, kind) for kind in ("utility", "citation", "misc")]
    rule = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "$15.00"}
    question = asked(admin_client.put(AUTOMATIC, json=rule))
    assert question["because"] == [
        "The next daily run adds late fees of $35.00 in total to 3 overdue bills.", "3 emails will be sent.",
        "A late fee cannot be taken off a bill on its own.",
    ]
    assert asked(admin_client.put(AUTOMATIC, json={**rule, "send_emails": False}))["because"][1] == "Nobody will be emailed."
    assert ([due(b) for b in bills], sent) == (["$100.00"] * 3, [])
    assert ok(admin_client.get(AUTOMATIC))["auto_late_fees_enabled"] is False
    automatic(admin_client)
    assert late_fees.run_daily_late_fees_and_delinquency()["late_fees_applied"] == 3
    assert [due(b) for b in bills] == ["$105.00", "$115.00", "$115.00"]
    ok(admin_client.put(AUTOMATIC, json=rule))  # everybody is charged already


def test_automatic_fees_ask_only_when_turned_on_and_somebody_is_charged(admin_client):
    overdue(admin_client, "utility")
    overdue(admin_client)
    turn_off("utilities")
    rule = {"auto_late_fees_enabled": True, "grace_days": 0, "flat_fee": "15"}
    assert "$15.00 in total to 1 overdue bill." in asked(admin_client.put(AUTOMATIC, json=rule))["because"][0]
    ok(admin_client.put(AUTOMATIC, json={**rule, "auto_late_fees_enabled": False}))
    ok(admin_client.put(AUTOMATIC, json={**rule, "flat_fee": "0"}))
    ok(admin_client.put(AUTOMATIC, json={**rule, "grace_days": 90}))


def test_the_settings_name_the_bills_that_follow_their_own_rule(admin_client):
    assert ok(admin_client.get(AUTOMATIC))["own_rules"] == ["Utility"]
    ok(admin_client.patch("/api/modules/admin/utilities", json={"features": {"late_fees": False}}))
    assert ok(admin_client.get(AUTOMATIC))["own_rules"] == []


def test_the_audit_log_says_what_the_automatic_fee_became(admin_client):
    automatic(admin_client, grace_days=7)
    summary = sql("SELECT summary FROM core_audit_log WHERE action = 'billing.automation_updated' ORDER BY id DESC LIMIT 1")[0]
    assert summary.startswith("Automatic late fees on: $15.00 or 0% after 7 days")


def test_the_question_counts_only_open_bills_not_yet_charged(admin_client):
    waived, charged, _open = (overdue(admin_client) for _ in range(3))
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", waived["id"])
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", charged["id"])
    question = asked(admin_client.post(BILLS, json={"bill_type": "citation", "flat_fee": "15"}))
    assert question["title"] == "Apply citation late fees now?"
    assert "$15.00 in total to 1 overdue bill." in question["because"][0]
    assert question["because"][1] == "Nobody will be emailed."
    overdue(admin_client)
    mail_settings()
    question = asked(admin_client.post(BILLS, json={"bill_type": "citation", "flat_fee": "15", "send_emails": True}))
    assert question["because"][1] == "2 emails will be sent."


def test_a_fine_that_names_a_water_account_adds_nothing_to_its_balance(admin_client):
    made = make_account(admin_client)
    fine = overdue(admin_client, account_number=made["account_number"])
    before = account(made["id"])["previous_balance"]
    ok(agree(admin_client, "POST", BILLS, json={"bill_type": "citation", "flat_fee": "15"}))
    assert due(fine) == "$115.00"
    assert account(made["id"])["previous_balance"] == before


def test_a_run_that_charges_nothing_is_not_in_the_audit_log(admin_client):
    make_bill(admin_client)
    ok(agree(admin_client, "POST", BILLS, json={"bill_type": "citation", "flat_fee": "15"}))
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'bill.apply_late_fees'") == (0,)


def test_emails_need_somewhere_to_wait_until_the_fees_are_saved():
    from app.payments.late_fees import apply_late_fees_impl

    with pytest.raises(ValueError, match="deferred_emails"):
        apply_late_fees_impl(None, 1500, 0.0, send_emails=True, allowed_bill_types={"citation"})


def test_the_settings_can_be_read_before_any_are_saved(admin_client):
    sql("DELETE FROM billing_automation_settings WHERE id = 1 RETURNING id")
    assert ok(admin_client.get(AUTOMATIC))["auto_late_fees_enabled"] is False


def test_the_daily_run_is_off_when_no_billing_module_is_on(admin_client):
    from app.payments import late_fees

    automatic(admin_client)
    sql("UPDATE core_modules SET enabled = FALSE RETURNING module_id")
    assert late_fees.run_daily_late_fees_and_delinquency()["enabled"] is False


def test_the_flat_fee_can_be_left_blank(admin_client):
    ok(admin_client.put(AUTOMATIC, json={"auto_late_fees_enabled": True, "flat_fee": "", "percent_fee": 5}))
    assert ok(admin_client.get(AUTOMATIC))["flat_fee"] == "$0.00"


@pytest.mark.parametrize(("bill_type", "noun"), [("citation", "Citation"), ("utility", "Bill")])
def test_the_notices_name_what_is_owed(admin_client, monkeypatch, bill_type, noun):
    from app.payments import late_fees

    bodies = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda _to, _subject, body, **_k: bodies.append(body) or True)
    bill = overdue(admin_client, bill_type)
    charged = overdue(admin_client, bill_type)
    bodies.clear()  # the notices of the new bills
    sql("UPDATE municipal_bills SET late_fee_applied = TRUE WHERE id = %s", charged["id"])
    automatic(admin_client)
    late_fees.run_daily_late_fees_and_delinquency()
    assert len(bodies) == 2
    assert all("Look up and pay online with Reference #" in b and b.endswith("Or contact City Hall to pay.") for b in bodies)
    assert any(f"{noun} {bill['reference_number']} (originally due" in b for b in bodies)
    assert any(f"{noun} {charged['reference_number']} (due" in b and "has not been paid in full" in b for b in bodies)


@pytest.mark.parametrize("status", ["paid", "waived"])
def test_a_bill_settled_while_the_fees_are_charged_gets_none(admin_client, status):
    from app.db import pool
    from app.payments.late_fees import _charge_late_fee

    bill = make_bill(admin_client)
    with pool.connection() as conn:
        listed = conn.execute("SELECT * FROM municipal_bills WHERE id = %s", (bill["id"],)).fetchone()
        conn.execute("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", (status, bill["id"]))
        assert _charge_late_fee(conn, listed, 500) is None
    assert sql("SELECT amount_due_cents, late_fee_applied FROM municipal_bills WHERE id = %s", bill["id"]) == (10000, False)


def test_a_bill_that_got_its_late_fee_meanwhile_gets_no_second_one(admin_client):
    from app.db import pool
    from app.payments.late_fees import _charge_late_fee

    bill = make_bill(admin_client)
    with pool.connection() as conn:
        listed = conn.execute("SELECT * FROM municipal_bills WHERE id = %s", (bill["id"],)).fetchone()
        assert _charge_late_fee(conn, listed, 500) == "$105.00"
        assert _charge_late_fee(conn, listed, 700) is None
    assert sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"]) == (10500,)
