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
    {"line_items": [{"label": "Fine", "amount": "60"}, {"label": "Fee", "amount": "40"}, {"label": "Second notice", "amount": "0"}]},
    {"line_items": []},
])
def test_a_citation_that_says_enough_is_saved(admin_client, change):
    assert enter(admin_client, **change).status_code == 201


def test_a_citation_can_be_due_today_and_no_earlier(admin_client):
    assert enter(admin_client, due_date=day(-1)).status_code == 400
    ok(enter(admin_client, due_date=day(0)), 201)


def test_other_bills_need_none_of_this(admin_client):
    ok(admin_client.post(BILLS, json={
        "bill_type": "utility", "amount_due": "$2,000,000"}), 201)


BILL_TYPES = pytest.mark.parametrize("bill_type", ["utility", "citation", "license", "misc"])


@BILL_TYPES
def test_the_lines_of_every_kind_of_bill_add_up_to_its_total(admin_client, bill_type):
    lines = [{"label": "Base", "amount": "60"}, {"label": "Fee", "amount": "40"}]
    refused = enter(admin_client, bill_type=bill_type, line_items=lines[:1])
    assert refused.status_code == 400
    assert refused.json()["detail"][0]["msg"] == "The line items add up to $60.00, not the total of $100.00"
    ok(enter(admin_client, bill_type=bill_type, line_items=lines), 201)


@BILL_TYPES
@pytest.mark.parametrize("line", [{"label": "Expired meter"}, {"label": "Fine 60", "amount": ""}, {"label": "Fine", "amount": "1,23"}])
def test_a_line_with_no_amount_is_refused(admin_client, bill_type, line):
    """The form sends a line without a colon as a name with no amount."""
    refused = enter(admin_client, bill_type=bill_type, line_items=[{"label": "Base", "amount": "100"}, line])
    assert (refused.status_code, sql("SELECT count(*) FROM municipal_bills")) == (422, (0,))


def test_new_lines_of_a_saved_bill_add_up_too(admin_client):
    bill = make_bill(admin_client, bill_type="misc")
    url, lines = f"{BILLS}/{bill['id']}", [{"label": "Permit", "amount": "80"}]
    assert admin_client.patch(url, json={"line_items": lines}).status_code == 400
    assert ok(admin_client.patch(url, json={"line_items": lines, "amount_due": "80"}))["amount_due"] == "$80.00"
    statement = make_bill(admin_client, bill_type="utility")
    ok(admin_client.patch(f"{BILLS}/{statement['id']}", json={"line_items": lines}))  # the other $20 is an old balance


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
