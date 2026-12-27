"""A utility statement writes its dates one way and says how to pay online."""

import io
import json

import pytest
from pypdf import PdfReader

from tests.support.payments import make_account, ok, sql
from tests.support.questions import agree

PAY_PAGE = "http://testserver"


def _text(pdf: bytes) -> str:
    return "".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)


def _packed(text: str) -> str:
    return "".join(text.split())


def _statement(admin, **over):
    made = make_account(admin)
    return ok(agree(admin, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "billing_date": "2027-03-25", "due_date": "2027-04-25",
        "service_period_from": "2027-01-01", "service_period_to": "2027-03-20",
        "meter_readings": [{"meter_id": "M-1", "prev_date": "2027-01-02", "cur_date": "2027-03-19", "prev_read": 1, "cur_read": 9}],
        "line_items_override": [{"label": "Water", "amount": "25"}], **over,
    }), 201)


def _printed(admin, bill) -> str:
    res = admin.get(f"/api/payments/bills/{bill['id']}/receipt.pdf")
    assert res.status_code == 200, res.text
    return _text(res.content)


def _take_payments(config, *, enabled=False, api_key=""):
    sql(
        "INSERT INTO core_integrations (provider, enabled, api_key, config) VALUES ('stripe', %s, %s, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = EXCLUDED.enabled, api_key = EXCLUDED.api_key, config = EXCLUDED.config",
        enabled, api_key, json.dumps(config),
    )


def test_every_date_on_a_statement_is_written_the_same_way(admin_client):
    printed = _printed(admin_client, _statement(admin_client))
    assert "2027-" not in printed
    for day in ("25 Mar 2027", "25 Apr 2027", "1 Jan 2027", "20 Mar 2027", "2 Jan 2027", "19 Mar 2027"):
        assert day in printed


@pytest.mark.parametrize("how", [
    {"config": {"external_payment_url": "https://pay.example.org"}},
    {"config": {}, "enabled": True, "api_key": "sk_test_1"},
])
def test_a_statement_says_where_to_pay_online(admin_client, how):
    _take_payments(**how)
    bill = _statement(admin_client)
    assert _packed(f"Pay online: {PAY_PAGE}/pay?ref={bill['reference_number']}") in _packed(_printed(admin_client, bill))


@pytest.mark.parametrize("how", [
    None,
    {"config": {}, "enabled": False, "api_key": "sk_test_1"},
    {"config": {}, "enabled": True, "api_key": ""},
])
def test_a_city_with_no_online_payment_prints_no_address(admin_client, how):
    if how:
        _take_payments(**how)
    assert "Pay online" not in _printed(admin_client, _statement(admin_client))


def test_no_address_when_residents_cannot_look_up_utility_bills(admin_client, monkeypatch):
    _take_payments({"external_payment_url": "https://pay.example.org"})
    monkeypatch.setattr("app.payments.bill_pdfs.public_bill_types", lambda: set())
    assert "Pay online" not in _printed(admin_client, _statement(admin_client))


@pytest.mark.parametrize(("change", "shown"), [
    ({}, True),
    ({"payment_status": "partial"}, True),
    ({"payment_status": "paid", "balance_due": "$0.00"}, False),
    ({"balance_due": "$0.00"}, False),
    ({"balance_due": ""}, False),
    ({"balance_due": "$1,200.00"}, True),
    ({"reference_number": ""}, False),
])
def test_only_a_bill_with_something_to_pay_gives_the_address(change, shown):
    from app.payments.bill_pdfs import render_bill_pdf

    bill = {"reference_number": "UTIL-1", "bill_type": "utility", "payment_status": "unpaid", "amount_due": "$25.00",
            "balance_due": "$25.00", "line_items": [], **change}
    assert ("Pay online" in _text(render_bill_pdf(bill, pay_page=PAY_PAGE))) is shown
    assert "Pay online" not in _text(render_bill_pdf(bill))
