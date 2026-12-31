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
"""What differs from one type of bill to the next, and what does not depend on its module."""

from unittest.mock import MagicMock

import pytest

from fastapi import HTTPException

from app import registry
from app.modules.citations.queries import search_citations
from app.modules.utilities.queries import search_statements
from app.payments import bill_checkout
from app.payments.bill_kinds import bill_kinds, bill_name, find_bill_kind, public_bill_types
from app.payments.bill_pdfs import render_bill_pdf
from app.payments.bills import ALL_BILL_TYPES, bill_ledger_route, bill_types_allowed_for, lookup_hint
from tests.support.assistant import act
from tests.support.payments import make_bill, ok, turn_off, upload
from tests.support.rows import row

BILLS = "/api/payments/bills"


def test_a_bill_of_a_type_that_no_module_issues_is_a_plain_bill(monkeypatch):
    monkeypatch.setattr(registry, "_REGISTERED", {})
    assert bill_name("citation", "CIT-1") == "bill CIT-1"
    pdf = render_bill_pdf({"reference_number": "CIT-1", "bill_type": "citation", "payment_status": "unpaid", "amount_due": "$5.00", "payer_name": "Pat"})
    assert pdf.startswith(b"%PDF")


def test_every_type_is_described_once_by_the_module_that_issues_it():
    assert sorted(kind.bill_type for kind in bill_kinds()) == sorted(ALL_BILL_TYPES)
    assert {kind.bill_type: kind.module for kind in bill_kinds() if kind.module} == {
        "utility": "utilities", "citation": "citations", "license": "licensing",
    }
    for module in registry.get_all_registered_modules():
        assert {kind.module for kind in module.billing.bill_kinds} <= {module.id}
        for kind in module.billing.bill_kinds:
            assert {kind.late_fee_feature, kind.import_feature} - {""} <= {f["key"] for f in module.features}
            assert kind.permission in {p["key"] for p in module.permissions}


@pytest.fixture()
def without_citations(monkeypatch):
    """The app as it is with the Citations folder deleted."""
    kept = {module.id: module for module in registry.get_all_registered_modules() if module.id != "citations"}
    monkeypatch.setattr(registry, "_REGISTERED", kept)
    monkeypatch.setattr("app.payments.bill_kinds.is_public_card_enabled", lambda _card: True)


def test_bills_of_a_module_that_is_not_installed_are_left_to_administrators(without_citations):
    assert find_bill_kind("citation") is None
    assert "citation" in bill_types_allowed_for({"permissions": ["billing.manage"]})
    assert bill_types_allowed_for({"permissions": ["citations.manage"]}) == set()
    assert public_bill_types() == {"utility", "license", "misc"}
    bill = row(id=1, reference_number="CIT-1", bill_type="citation", payer_email="pat@example.com")
    with pytest.raises(HTTPException) as refused:
        bill_checkout._require_bill_payer(None, bill, "CIT-1")
    assert refused.value.status_code == 404


@pytest.mark.parametrize(("permission", "types"), [
    ("billing.manage", {"utility", "citation", "license", "misc"}),
    ("utilities.manage", {"utility"}),
    ("citations.manage", {"citation"}),
    ("licensing.manage", {"license", "misc"}),
    ("permits.review", set()),
])
def test_each_permission_opens_its_own_bills(permission, types):
    assert bill_types_allowed_for({"permissions": [permission]}) == types


@pytest.mark.parametrize(("bill_type", "page"), [
    ("utility", "utilities-manage/ledger"), ("citation", "citations-manage"),
    ("license", "license-fees"), ("misc", "license-fees"), ("", "license-fees"),
])
def test_staff_are_sent_to_the_page_that_lists_the_bill(bill_type, page):
    assert bill_ledger_route(bill_type) == page


@pytest.mark.parametrize(("bill_type", "amount_counts"), [("utility", True), ("citation", False), ("license", False)])
def test_only_utility_customers_are_told_that_the_amount_will_do(bill_type, amount_counts):
    assert ("the amount billed" in lookup_hint(bill_type, "R-1")) is amount_counts


@pytest.mark.parametrize(("bill_type", "prefix"), [("utility", "UTIL"), ("citation", "CIT"), ("license", "LIC"), ("misc", "FEE")])
def test_a_bill_without_a_number_gets_one_for_its_type(admin_client, bill_type, prefix):
    assert make_bill(admin_client, bill_type=bill_type)["reference_number"].startswith(f"{prefix}-")


@pytest.mark.parametrize(("module", "bill_type"), [("utilities", "utility"), ("citations", "citation"), ("licensing", "license")])
def test_staff_still_handle_the_bills_of_a_module_that_is_off(admin_client, module, bill_type):
    bill = make_bill(admin_client, bill_type=bill_type)
    turn_off(module)
    assert [b["id"] for b in ok(admin_client.get(BILLS, params={"q": bill["reference_number"]}))] == [bill["id"]]
    paid = ok(admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    assert paid["payment_status"] == "paid"


@pytest.mark.parametrize(("module", "bill_type"), [("utilities", "utility"), ("citations", "citation"), ("licensing", "license")])
def test_no_bills_are_added_for_a_module_that_is_off(admin_client, module, bill_type):
    fee = make_bill(admin_client, bill_type="misc")
    turn_off(module)
    new = {"bill_type": bill_type, "amount_due": "10.00", "reference_number": "NEW-1"}
    file = upload(admin_client, f"{BILLS}/import-csv", f"reference_number,bill_type,amount_due\nNEW-1,{bill_type},10.00\n")
    for res in (admin_client.post(BILLS, json=new), file, admin_client.patch(f"{BILLS}/{fee['id']}", json={"bill_type": bill_type})):
        assert res.status_code == 404 and "turned off" in res.json()["detail"]
    assert [b["id"] for b in ok(admin_client.get(BILLS))] == [fee["id"]]
    make_bill(admin_client, bill_type="misc")  # belongs to no module


def test_no_bills_are_added_for_a_module_that_is_not_installed(without_citations):
    from app.payments.bill_access import refuse_new_bills_while_off

    with pytest.raises(HTTPException, match="Citation bills cannot be added") as refused:
        refuse_new_bills_while_off("citation")
    assert refused.value.status_code == 404


def _clerk(permission):
    return {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": [permission]}


@pytest.mark.parametrize(("bill_type", "permissions"), [
    ("utility", {"utilities.manage", "billing.manage"}),
    ("citation", {"citations.manage", "billing.manage"}),
    ("license", {"licensing.manage", "billing.manage"}),
    ("misc", {"licensing.manage", "billing.manage"}),
])
def test_the_assistant_records_payments_for_the_same_people_as_the_screen(monkeypatch, bill_type, permissions):
    from app.ai_assistant.catalog import check_tool_access
    from app.ai_assistant import billing_tools
    from app.payments.bills import bill_types_allowed_for

    monkeypatch.setattr(registry, "is_module_enabled", lambda _module: True)
    monkeypatch.setattr(billing_tools, "pool", MagicMock())
    conn = billing_tools.pool.connection.return_value.__enter__.return_value
    conn.execute.return_value.fetchone.return_value = row(id=1, bill_type=bill_type)

    def reaches_the_amount(permission):
        user = _clerk(permission)
        if check_tool_access("record_bill_payment", user) or check_tool_access("update_bill", user):
            return False
        return "amount_paid" in act("record_bill_payment", {"reference_number": "R-1", "amount_paid": "none"}, user)[0]["error"]

    asked = ("utilities.manage", "citations.manage", "licensing.manage", "billing.manage", "settings.manage")
    assert {p for p in asked if reaches_the_amount(p)} == permissions
    assert {p for p in asked if bill_type in bill_types_allowed_for(_clerk(p))} == permissions


def test_the_assistant_leaves_bills_alone_when_no_module_handles_them(without_citations, monkeypatch):
    from app.ai_assistant import billing_tools

    monkeypatch.setattr(registry, "get_enabled_module_ids", lambda: list(registry._REGISTERED))
    monkeypatch.setattr(billing_tools, "pool", MagicMock())
    conn = billing_tools.pool.connection.return_value.__enter__.return_value
    conn.execute.return_value.fetchone.return_value = row(id=1, bill_type="citation")
    user = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
    answer = act("record_bill_payment", {"reference_number": "R-1", "amount_paid": "5"}, user)[0]
    assert "not installed" in answer["error"]


def test_the_assistants_searches_look_in_their_own_columns(admin_client):
    from app.db import pool

    citation = make_bill(admin_client, service_address="9 Pine St", payer_email="pine@example.com", description="Parking")
    water = make_bill(admin_client, bill_type="utility", account_number="PINE-1", description="Parking")
    paid = make_bill(admin_client, service_address="9 Pine St", description="Speeding")
    ok(admin_client.post(f"{BILLS}/{paid['id']}/record-payment", json={"payment_amount": "100.00"}))

    def found(search, text, status=""):
        with pool.connection() as conn:
            return [r["id"] for r in search(conn, text, status, 20)]

    assert found(search_citations, "pine") == [paid["id"], citation["id"]]
    assert found(search_citations, "pine", "unpaid") == [citation["id"]]
    assert found(search_citations, "pine@example.com") == []
    assert found(search_citations, "parking") == [citation["id"]]
    assert found(search_statements, "pine") == [water["id"]]
    assert found(search_statements, "parking") == []
    assert found(search_statements, "") == [water["id"]]


def test_the_ledger_searches_every_detail_and_filters_contests(admin_client):
    bill = make_bill(admin_client, payer_email="pine@example.com", account_number="A-77", description="50% off sign")
    ok(admin_client.patch(f"{BILLS}/{bill['id']}", json={"dispute_status": "upheld"}))
    make_bill(admin_client)

    def found(**params):
        return [b["id"] for b in ok(admin_client.get(BILLS, params=params))]

    for text in ("pine@example", "a-77", "off sign", bill["reference_number"]):
        assert found(q=text) == [bill["id"]], text
    assert found(dispute_status="resolved") == found(dispute_status="any") == [bill["id"]]
    assert found(dispute_status="contested") == []
