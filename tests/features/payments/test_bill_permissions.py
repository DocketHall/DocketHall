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
"""Which staff may see and change which bills."""

import pytest

from app.payments import stripe_api
from app.text.words import words_for
from tests.support.days import day
from tests.support.payments import clerk, deliver, event, make_bill, make_permit, ok, sql, turn_off, upload
from tests.support.questions import agree

BILLS = "/api/payments/bills"


def requests_on(bill):
    """Every way to open or change one bill."""
    url = f"{BILLS}/{bill['id']}"
    return {
        "change": ("PATCH", url, {"notes": "changed"}),
        "delete": ("DELETE", url, None),
        "ledger": ("GET", f"{url}/transactions", None),
        "receipt": ("GET", f"{url}/receipt.pdf", None),
        "payment": ("POST", f"{url}/record-payment", {"payment_amount": "5.00"}),
        "refund": ("POST", f"{url}/refund", {"refund_amount": "5.00"}),
        "reopen": ("POST", f"{url}/reopen", None),
    }


@pytest.mark.parametrize("what", ["change", "delete", "ledger", "receipt", "payment", "refund", "reopen"])
def test_staff_cannot_reach_a_bill_of_another_department(admin_client, what):
    utilities = clerk("utilities.manage")
    bill = make_bill(admin_client, bill_type="citation")
    if what in ("refund", "reopen"):
        ok(admin_client.post(f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    before = sql("SELECT row_to_json(b) FROM municipal_bills b WHERE id = %s", bill["id"])
    method, url, body = requests_on(bill)[what]
    res = utilities.request(method, url, json=body)
    assert res.status_code == 403, res.text
    assert "citation billing" in res.json()["detail"]
    assert sql("SELECT row_to_json(b) FROM municipal_bills b WHERE id = %s", bill["id"]) == before
    assert agree(admin_client, method, url, json=body, reason="Entered by mistake").status_code == 200


def test_a_payment_is_checked_against_the_type_of_the_bill_named(admin_client):
    citations = clerk("citations.manage")
    make_bill(citations)  # an older bill that this clerk may take payments for
    theirs = make_bill(admin_client, bill_type="utility", account_number="ACCT-THEIRS")
    res = citations.post(f"{BILLS}/{theirs['id']}/record-payment", json={"payment_amount": "5.00"})
    assert res.status_code == 403, res.text
    assert sql("SELECT amount_paid_cents FROM municipal_bills WHERE id = %s", theirs["id"]) == (None,)


def test_staff_create_bills_only_for_their_department(admin_client):
    citations = clerk("citations.manage")
    assert citations.post(BILLS, json={"bill_type": "utility", "amount_due": "5.00"}).status_code == 403
    mine = make_bill(citations, bill_type="citation")
    assert citations.patch(f"{BILLS}/{mine['id']}", json={"bill_type": "license"}).status_code == 403
    assert sql("SELECT bill_type FROM municipal_bills WHERE id = %s", mine["id"])[0] == "citation"


def test_an_import_with_another_departments_bill_saves_nothing(admin_client):
    citations = clerk("citations.manage")
    header = "reference_number,bill_type,amount_due\n"
    res = upload(citations, f"{BILLS}/import-csv", f"{header}NEW-1,citation,10.00\nNEW-2,utility,10.00\n")
    assert res.status_code == 403
    assert sql("SELECT count(*) FROM municipal_bills WHERE reference_number LIKE 'NEW-%%'")[0] == 0


def test_an_import_cannot_take_over_another_departments_bill(admin_client):
    bill = make_bill(admin_client, bill_type="utility", reference_number="UTIL-9")
    res = upload(clerk("citations.manage"), f"{BILLS}/import-csv", "reference_number,bill_type,amount_due\nUTIL-9,citation,1.00\n")
    assert res.status_code == 403
    assert sql("SELECT bill_type, amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"]) == ("utility", 10000)


@pytest.mark.parametrize(("permission", "types"), [
    ("utilities.manage", {"utility"}), ("citations.manage", {"citation"}), ("licensing.manage", {"license", "misc"}),
    ("billing.manage", {"utility", "citation", "license", "misc"}),
])
def test_lists_and_totals_hold_only_the_departments_bills(admin_client, permission, types):
    for bill_type in ("utility", "citation", "license", "misc"):
        make_bill(admin_client, bill_type=bill_type, gl_account_code=bill_type)
    staff = clerk(permission)
    assert {b["bill_type"] for b in ok(staff.get(BILLS))} == types
    assert {g["gl_account_code"] for g in ok(staff.get("/api/payments/reconciliation"))["summary"]} == types
    exported = staff.get("/api/payments/reconciliation.csv").text.splitlines()[1:]
    assert {line.split(",")[1] for line in exported} == {words_for("bill_type", kind) for kind in types}


def test_late_fees_can_be_charged_only_by_the_department(admin_client):
    bill = make_bill(admin_client, bill_type="utility", due_date=day(-5))
    citations = clerk("citations.manage")
    assert agree(citations, "POST", f"{BILLS}/apply-late-fees", json={"bill_type": "utility"}).status_code == 403
    assert ok(agree(citations, "POST", f"{BILLS}/apply-late-fees", json={"bill_type": "citation"}))["applied"] == 0
    assert sql("SELECT amount_due_cents FROM municipal_bills WHERE id = %s", bill["id"])[0] == 10000


def test_automatic_late_fees_are_set_by_staff_for_all_bills(admin_client):
    url = "/api/payments/automation-settings"
    for permission in ("utilities.manage", "citations.manage", "licensing.manage"):
        assert clerk(permission).put(url, json={"auto_late_fees_enabled": True}).status_code == 403
    ok(clerk("billing.manage").put(url, json={"auto_late_fees_enabled": True}))


@pytest.mark.parametrize("url", [
    BILLS, "/api/payments/unapplied", "/api/payments/reconciliation", "/api/payments/automation-settings",
    "/api/utilities/accounts", "/api/utilities/settings",
])
def test_staff_for_city_settings_do_not_handle_bills(api_client, url):
    assert clerk("settings.manage").get(url).status_code == 403
    ok(clerk("billing.manage").get(url))


def test_permit_fees_are_totalled_only_for_permit_staff(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    url = "/api/payments/reconciliation.csv"
    billing_only, both = clerk("licensing.manage"), clerk("licensing.manage", "permits.manage")
    assert permit["permit_number"] not in billing_only.get(url).text
    assert billing_only.get(url, params={"bill_type": "permit"}).status_code == 403
    assert permit["permit_number"] in both.get(url).text
    turn_off("permits")
    assert permit["permit_number"] not in both.get(url).text
    assert both.get(url, params={"bill_type": "permit"}).status_code == 403


def test_held_payments_are_seen_and_settled_only_by_the_department(admin_client, anon_client, monkeypatch):

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    bill = make_bill(admin_client, bill_type="utility")
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
    ok(deliver(anon_client, event("bill", bill["id"], 10000)))
    held = ok(clerk("utilities.manage").get("/api/payments/unapplied"))
    assert len(held) == 1
    citations = clerk("citations.manage")
    assert ok(citations.get("/api/payments/unapplied")) == []
    assert citations.post(f"/api/payments/unapplied/{held[0]['id']}/resolve", json={"action": "refunded"}).status_code == 404


def test_a_held_payment_is_not_applied_to_a_bill_of_another_department(admin_client, anon_client, monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    bill, citation = make_bill(admin_client, bill_type="utility"), make_bill(admin_client, bill_type="citation")
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
    ok(deliver(anon_client, event("bill", bill["id"], 10000)))
    utilities = clerk("utilities.manage")
    [held] = ok(utilities.get("/api/payments/unapplied"))
    refused = agree(utilities, "POST", f"/api/payments/unapplied/{held['id']}/resolve",
                    json={"action": "apply_to_bill", "reference_number": citation["reference_number"]})
    assert refused.status_code == 403
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", citation["id"]) == ("unpaid",)
    assert len(ok(utilities.get("/api/payments/unapplied"))) == 1
