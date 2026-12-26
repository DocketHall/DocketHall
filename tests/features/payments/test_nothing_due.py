"""A statement totaling $0.00 takes no payment and no reminder."""

from tests.support.payments import days_ago, make_account, ok, sql


def _zero_statement(admin):
    made = make_account(admin, customer_email="pat@example.com")
    return ok(admin.post("/api/utilities/generate-bill", json={"account_id": made["id"], "due_date": days_ago(90)}), 201)


def test_no_payment_is_recorded_on_it_by_accident(admin_client):
    bill = _zero_statement(admin_client)
    assert bill["amount_due"] == "$0.00"
    url = f"/api/payments/bills/{bill['id']}/record-payment"
    refused = admin_client.post(url, json={"payment_amount": "5"})
    assert refused.status_code == 409 and "more than the $0.00 still owed" in refused.json()["detail"]
    ok(admin_client.post(url, json={"payment_amount": "5", "allow_overpayment": True}))


def test_no_one_is_reminded_to_pay_it(admin_client, monkeypatch):
    from app import mail
    from app.db import pool
    from app.payments.late_fees import _send_delinquency_notices

    sent = []
    monkeypatch.setattr(mail, "send_direct_email", lambda to, *a, **kw: sent.append(to) or 1)
    _zero_statement(admin_client)
    with pool.connection() as conn, conn.transaction():
        assert _send_delinquency_notices(conn, {"utility"}, 15, None) == 0
    sql("UPDATE municipal_bills SET amount_due_cents = 1")
    with pool.connection() as conn, conn.transaction():
        assert _send_delinquency_notices(conn, {"utility"}, 15, None) == 1
    assert sent == [["pat@example.com"]]
