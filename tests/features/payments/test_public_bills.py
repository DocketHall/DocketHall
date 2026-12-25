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
"""What the public can learn about bills."""

import re

import pytest

from tests.support.payments import import_batch, make_bill, ok, sql, turn_off

LOOKUP = "/api/payments/bills/public-lookup"


def lookup(client, bill, verify="payer"):
    return ok(client.get(LOOKUP, params={"q": bill["reference_number"], "verify": verify}))


def receipt(client, bill, verify="payer"):
    return client.get(f"/api/payments/public/bills/{bill['reference_number']}/receipt.pdf", params={"verify": verify})


@pytest.mark.parametrize(("bill_type", "public"), [("utility", True), ("citation", True), ("license", False), ("misc", False)])
def test_only_utility_bills_and_citations_are_public(admin_client, anon_client, bill_type, public):
    bill = make_bill(admin_client, bill_type=bill_type)
    assert len(lookup(anon_client, bill)) == int(public)
    assert receipt(anon_client, bill).status_code == (200 if public else 404)


@pytest.mark.parametrize(("hidden", "bill_type"), [("utilities", "utility"), ("citations", "citation")])
def test_bills_of_a_hidden_service_are_not_public(admin_client, anon_client, hidden, bill_type):
    bill = make_bill(admin_client, bill_type=bill_type)
    sql("UPDATE site_settings SET home_hidden_cards = to_jsonb(ARRAY[%s]) WHERE id = 1", hidden)
    assert lookup(anon_client, bill) == []
    assert receipt(anon_client, bill).status_code == 404


def test_the_public_sees_only_listed_statement_details(admin_client, anon_client):
    bill = make_bill(admin_client, payer_email="pat@example.com", notes="Staff note")
    sql("""UPDATE municipal_bills SET statement_meta = '{"cycle": "Q4", "customer_name": "Pat", "added_later": "x"}' WHERE id = %s""", bill["id"])
    seen = lookup(anon_client, bill)[0]
    assert seen["statement_meta"] == {"cycle": "Q4"}
    assert not {"payer_name", "payer_email", "notes", "created_by", "payment_ref", "dispute_notes"} & set(seen)


def test_a_citation_number_cannot_be_worked_out_from_the_complaint(api_client):
    from app.db import pool
    from app.modules.citations.bills import bill_fine

    for number in ("CMP-1", "CMP-2"):
        with pool.connection() as conn:
            bill_fine(conn, complaint_number=number, property_address="7 Elm St", ordinance_section="4-2", fine_cents=5000)
        reference = sql("SELECT reference_number FROM municipal_bills WHERE account_number = %s", number)[0]
        assert re.fullmatch(f"CIT-{number}-[0-9A-F]{{8}}", reference)


@pytest.mark.parametrize("url", [
    "/api/payments/public/bills/{reference}/receipt.pdf?verify=payer",
    "/api/payments/bills/{id}/receipt.pdf",
    "/api/payments/bills/import-template.csv",
    "/api/payments/reconciliation.csv",
    "/api/utilities/batches/{batch}/statements.pdf",
    "/api/utilities/csv-template",
    "/api/utilities/tax-certification.csv",
    "/api/utilities/tax-certification.pdf",
])
def test_billing_downloads_are_never_kept_by_browsers_or_proxies(admin_client, anon_client, url):
    bill = make_bill(admin_client, bill_type="utility")
    batch = import_batch(admin_client)["batch_id"]
    client = anon_client if "/public/" in url else admin_client
    res = client.get(url.format(reference=bill["reference_number"], id=bill["id"], batch=batch))
    assert res.status_code == 200, res.text
    assert (res.headers["cache-control"], res.headers["x-content-type-options"]) == ("private, no-store", "nosniff")


@pytest.fixture()
def owner(applicant_client):
    """A signed-in resident with a verified email address, and that address."""
    me = ok(applicant_client.get("/api/me"))
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    return applicant_client, me["email"]


@pytest.mark.parametrize("bill_type", ["utility", "citation", "license", "misc"])
def test_the_number_alone_opens_a_bill_only_for_its_owner(admin_client, anon_client, owner, bill_type):
    client, email = owner
    bill = make_bill(admin_client, bill_type=bill_type, payer_email=email)
    assert [b["id"] for b in lookup(client, bill, verify="")] == [bill["id"]]
    assert receipt(client, bill, verify="").status_code == 200
    assert lookup(anon_client, bill, verify="") == []
    assert receipt(anon_client, bill, verify="").status_code == 404
    other = make_bill(admin_client, bill_type=bill_type, payer_email="other@example.com")
    assert lookup(client, other, verify="") == []
    assert receipt(client, other, verify="").status_code == 404


def test_an_unverified_email_opens_nothing(admin_client, applicant_client):
    email = ok(applicant_client.get("/api/me"))["email"]
    sql("UPDATE users SET email_verified = FALSE WHERE email = %s", email)
    bill = make_bill(admin_client, payer_email=email)
    assert lookup(applicant_client, bill, verify="") == []


def test_an_owner_does_not_see_bills_of_a_module_that_is_off(admin_client, owner):
    client, email = owner
    bill = make_bill(admin_client, bill_type="license", payer_email=email)
    turn_off("licensing")
    assert lookup(client, bill, verify="") == []
    assert receipt(client, bill, verify="").status_code == 404


def test_an_amount_with_too_many_digits_is_only_a_wrong_detail(admin_client, anon_client):
    from app.payments.bill_fields import BILL_AMOUNT_RE

    assert BILL_AMOUNT_RE.match("$1,234,567.89") and not BILL_AMOUNT_RE.match("9" * 40)
