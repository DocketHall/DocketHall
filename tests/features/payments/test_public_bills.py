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


@pytest.mark.parametrize("bill_type", ["utility", "citation", "license", "misc"])
def test_every_kind_of_bill_the_pay_page_names_can_be_looked_up(admin_client, anon_client, bill_type):
    bill = make_bill(admin_client, bill_type=bill_type)
    assert [b["id"] for b in lookup(anon_client, bill)] == [bill["id"]]
    assert receipt(anon_client, bill).status_code == 200
    assert lookup(anon_client, bill, verify="somebody") == []
    assert lookup(anon_client, bill, verify="") == []


@pytest.mark.parametrize(("bill_type", "public"), [("license", False), ("misc", True)])
def test_license_bills_close_with_their_module(admin_client, anon_client, bill_type, public):
    bill = make_bill(admin_client, bill_type=bill_type)
    turn_off("licensing")
    assert len(lookup(anon_client, bill)) == int(public)


@pytest.mark.parametrize("bill_type", ["license", "misc"])
def test_other_fees_close_when_no_bill_service_is_shown(admin_client, anon_client, bill_type):
    bill = make_bill(admin_client, bill_type=bill_type)
    make_bill(admin_client, bill_type="utility")
    sql("UPDATE site_settings SET home_hidden_cards = to_jsonb(ARRAY['utilities', 'citations']) WHERE id = 1")
    assert anon_client.get(LOOKUP, params={"q": bill["reference_number"], "verify": "payer"}).status_code == 404
    assert receipt(anon_client, bill).status_code == 404


def test_an_inspection_renewal_is_opened_by_its_number_and_a_detail_not_in_it(admin_client, anon_client):
    bill = make_bill(
        admin_client, bill_type="misc", reference_number="REN-COMP-4-2026", account_number="COMP-4",
        payer_name="Morgan Lee", service_address="312 Cedar Lane", amount_due="$75.00",
    )
    for detail in ("Lee", "312"):
        assert [b["id"] for b in lookup(anon_client, bill, verify=detail)] == [bill["id"]]
    # The account number is part of the bill's number, so it shows nothing more; nor does a standard fee.
    for detail in ("COMP-4", "$75.00"):
        assert lookup(anon_client, bill, verify=detail) == []
    assert ok(anon_client.get(LOOKUP, params={"q": "COMP-4", "verify": "REN-COMP-4-2026"})) == []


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


@pytest.mark.parametrize(("typed", "found"), [
    ("$1,234.50", 1), ("1234.5", 1), ("9" * 40, 0), ("1,2,34.50", 0), ("about 1234.50", 0), ("$", 0),
])
def test_the_amount_that_finds_a_bill_is_read_like_any_typed_amount(admin_client, anon_client, typed, found):
    bill = make_bill(admin_client, bill_type="utility", amount_due="1,234.50")
    assert len(lookup(anon_client, bill, verify=typed)) == found


@pytest.mark.parametrize(("total", "first"), [(5000, {"label": "Balance carried over", "amount": "$20.00"}),
                                              (2500, {"label": "Credit carried over", "amount": "-$5.00"}), (3000, None)])
def test_the_lines_of_a_utility_bill_add_up_for_whoever_pays_it(admin_client, anon_client, total, first):
    bill = make_bill(admin_client, bill_type="utility")
    sql("""UPDATE municipal_bills SET amount_due_cents = %s, line_items = '[{"label": "Water", "amount": "$30.00"}]' WHERE id = %s""", total, bill["id"])
    [shown] = lookup(anon_client, bill)
    assert shown["line_items"] == [*([first] if first else []), {"label": "Water", "amount": "$30.00"}]
