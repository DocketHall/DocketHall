"""What a citation entered by hand must say: how much, for what, against whom and by when."""

from datetime import timedelta

import pytest

from app.civic_time import city_today
from tests.support.assistant import done, refused
from tests.support.payments import make_bill, ok, sql

BILLS = "/api/payments/bills"


def day(offset):
    return (city_today() + timedelta(days=offset)).isoformat()


def enter(admin, **over):
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "description": "Parking", "amount_due": "$100.00", **over}
    return admin.post(BILLS, json=body)


@pytest.mark.parametrize(("change", "fields", "words"), [
    ({"amount_due": "$10,000,000,000"}, ["amount_due"], "A citation can be at most $1,000,000"),
    ({"amount_due": "$1,000,000.01"}, ["amount_due"], "A citation can be at most $1,000,000"),
    ({"description": "  "}, ["description"], "Describe the violation"),
    ({"payer_name": " "}, ["payer_name", "service_address"], "Enter the payer's name or the property address"),
    ({"due_date": "2020-01-01"}, ["due_date"], "The due date cannot be in the past"),
    ({"line_items": [{"label": "Fine", "amount": "60"}, {"label": "Fee", "amount": "39.99"}]}, ["line_items"],
     "The line items add up to $99.99, not the total of $100.00"),
])
def test_a_citation_that_cannot_be_right_is_refused(admin_client, change, fields, words):
    res = enter(admin_client, **change)
    assert res.status_code == 400, res.text
    detail = res.json()["detail"]
    assert [e["loc"][-1] for e in detail] == fields and detail[0]["msg"] == words
    assert sql("SELECT count(*) FROM municipal_bills") == (0,)


@pytest.mark.parametrize("change", [
    {"amount_due": "$1,000,000"},
    {"payer_name": "", "service_address": "12 Elm St"},
    {"due_date": ""},
    {"line_items": [{"label": "Fine", "amount": "60"}, {"label": "Fee", "amount": "40"}, {"label": "Note"}]},
    {"line_items": [{"label": "Expired meter"}]},
])
def test_a_citation_that_says_enough_is_saved(admin_client, change):
    assert enter(admin_client, **change).status_code == 201


def test_a_citation_can_be_due_today_and_no_earlier(admin_client):
    assert enter(admin_client, due_date=day(-1)).status_code == 400
    ok(enter(admin_client, due_date=day(0)), 201)


def test_other_bills_need_none_of_this(admin_client):
    ok(admin_client.post(BILLS, json={
        "bill_type": "utility", "amount_due": "$2,000,000", "due_date": "2020-01-01",
        "line_items": [{"label": "Water", "amount": "1"}]}), 201)


def test_a_citation_is_not_raised_past_the_limit(admin_client):
    bill = make_bill(admin_client)
    fee = make_bill(admin_client, bill_type="misc")
    for target, body in ((bill, {}), (fee, {"bill_type": "citation"})):
        res = admin_client.patch(f"{BILLS}/{target['id']}", json={**body, "amount_due": "$1,000,000.01"})
        assert res.status_code == 400 and res.json()["detail"][0]["loc"][-1] == "amount_due"
    ok(admin_client.patch(f"{BILLS}/{bill['id']}", json={"amount_due": "$1,000,000"}))
    ok(admin_client.patch(f"{BILLS}/{fee['id']}", json={"amount_due": "$1,000,000.01"}))


@pytest.mark.parametrize(("change", "field"), [
    ({"description": ""}, "description"),
    ({"payer_name": ""}, "payer_name"),
    ({"due_date": "2020-01-01"}, "due_date"),
])
def test_the_assistant_is_held_to_the_same_rules(admin_client, change, field):
    args = {"payer_name": "Pat", "description": "Parking", "amount_due": "50", **change}
    assert refused("create_citation", **args).startswith(f"{field}: ")
    assert sql("SELECT count(*) FROM municipal_bills") == (0,)


def test_the_assistant_issues_a_citation_that_says_enough(admin_client):
    done("create_citation", payer_name="", service_address="12 Elm St", description="Parking", amount_due="50", due_date=day(0))
