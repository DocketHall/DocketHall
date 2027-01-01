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
"""Bills handled through the assistant follow the same rules as bills handled by staff."""

import pytest

from app.text.words import in_sentence
from tests.support.payments import account, make_account, make_bill, ok, sql


@pytest.fixture()
def run(admin_client):
    from app.ai_assistant import execute_tool

    me = ok(admin_client.get("/api/me"))
    return lambda tool, bill, **args: execute_tool(tool, {"reference_number": bill["reference_number"], **args}, me)[0]


def test_a_payment_is_in_the_ledger_the_audit_log_and_the_account(admin_client, run):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"])
    assert run("record_bill_payment", bill, amount_paid="30")["payment_status"] == "partial"
    assert account(made["id"])["previous_balance"] == 70
    assert run("record_bill_payment", bill, amount_paid="70")["payment_status"] == "paid"
    assert account(made["id"])["previous_balance"] == 0
    rows = ok(admin_client.get(f"/api/payments/bills/{bill['id']}/transactions"))
    assert sorted((r["kind"], r["amount_cents"]) for r in rows) == [("payment", 3000), ("payment", 7000)]
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'bill.payment_recorded' AND target_id = %s", str(bill["id"]))[0] == 2


@pytest.mark.parametrize("status", ["paid", "waived", "refunded", "rolled_over", "certified_to_tax"])
def test_a_settled_bill_takes_no_payment(admin_client, run, status):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    refused = run("record_bill_payment", bill, amount_paid="10")
    assert refused["ok"] is False and in_sentence("bill_status", status) in refused["error"]
    assert admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "10"}).status_code == 409
    assert ok(admin_client.get(f"/api/payments/bills/{bill['id']}/transactions")) == []


def test_a_changed_amount_changes_the_account_balance(admin_client, run):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"])
    assert run("update_bill", bill, amount_due="40")["ok"]
    assert account(made["id"])["previous_balance"] == 40


def test_a_payment_that_is_undone_leaves_no_audit_entry(admin_client):
    from app.db import pool
    from app.payments.bills import apply_bill_payment

    bill = make_bill(admin_client)
    with pytest.raises(RuntimeError), pool.connection() as conn, conn.transaction():
        apply_bill_payment(conn, bill["id"], 1000, "check", "", "admin")
        raise RuntimeError("the rest of the request failed")
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'bill.payment_recorded'")[0] == 0


def test_the_assistants_answer_is_never_kept_by_browsers_or_proxies(admin_client, monkeypatch):
    from app.ai_assistant import streaming

    monkeypatch.setattr(streaming, "run_command", lambda *_a, **_k: {"reply": "Hi"})
    res = admin_client.post("/api/ai/command/stream", json={"prompt": "Hello"})
    assert res.status_code == 200 and "Hi" in res.text
    assert "no-store" in res.headers["cache-control"] and "private" in res.headers["cache-control"]
