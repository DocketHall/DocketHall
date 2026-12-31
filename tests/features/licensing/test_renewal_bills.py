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
"""Bills for licenses, registrations and inspections that are up for renewal."""

import pytest

from tests.support.clock import set_clock
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.permits import catch_mail, make_contractor, make_expiring_license
from tests.support.questions import agree

URL = "/api/permits/renewals"


def generate(admin, **over):
    return ok(agree(admin, "POST", f"{URL}/generate", json={"send_emails": False, **over}))


def now_costs(license_id, **use):
    """Change what the catalog charges for this license."""
    names = ", ".join(f"{name} = %s" for name in use)
    sql(f"UPDATE permit_uses SET {names} WHERE id = (SELECT permit_use_id FROM permits WHERE id = %s)", *use.values(), license_id)


def bills():
    from app.db import pool

    with pool.connection() as conn:
        return {r["reference_number"]: (r["amount_due_cents"], str(r["due_date"]), r["bill_type"]) for r in
                conn.execute("SELECT reference_number, amount_due_cents, due_date, bill_type FROM municipal_bills").fetchall()}


def test_each_kind_is_billed_its_own_fee_once(admin_client, applicant_client, monkeypatch):
    license_id, year = make_expiring_license(admin_client, applicant_client)
    set_clock(monkeypatch, f"{year}-06-10T18:00:00+00:00")
    sql("UPDATE permits SET expires_at = %s, fee_amount_cents = 15000 WHERE id = %s", f"{year}-06-20", license_id)
    now_costs(license_id, fee_amount_cents=8025)
    contractor = make_contractor(admin_client, license_expires_at=f"{year}-06-21")["id"]
    program = ok(admin_client.post("/api/permits/compliance-programs", json={
        "property_address": "12 Elm St", "next_inspection_date": f"{year}-06-22"}), 201)["id"]
    fees = {"default_license_fee": "1", "default_contractor_fee": "$1,100.50", "default_compliance_fee": "65.10"}
    assert generate(admin_client, **fees)["created_bills"] == 3
    expected = {
        f"REN-LIC-{license_id}-{year}": (8025, f"{year}-06-20", "license"),
        f"REN-CTR-{contractor}-{year}": (110050, f"{year}-06-21", "license"),
        f"REN-COMP-{program}-{year}": (6510, f"{year}-06-22", "misc"),
    }
    assert bills() == expected
    again = generate(admin_client, **fees)
    assert (again["created_bills"], again["skipped_existing"], bills()) == (0, 3, expected)


@pytest.mark.parametrize(("last_day", "listed"), [
    ("2028-04-01", False), ("2028-04-02", True), ("2028-07-31", True), ("2028-08-01", False)])
def test_renewals_reach_30_days_ahead_and_90_days_back(admin_client, monkeypatch, last_day, listed):
    make_contractor(admin_client, license_expires_at=last_day)
    set_clock(monkeypatch, "2028-07-02T04:59:59+00:00")  # still July 1 in the city
    assert len(ok(admin_client.get(f"{URL}/upcoming?days=30"))["items"]) == listed


@pytest.mark.parametrize("status", ["pending", "suspended"])
def test_a_contractor_who_may_not_work_is_not_billed(admin_client, monkeypatch, status):
    set_clock(monkeypatch, "2028-07-01T18:00:00+00:00")
    make_contractor(admin_client, license_expires_at="2028-07-10", status=status)
    assert generate(admin_client)["created_bills"] == 0


def test_the_notice_names_the_day_the_fee_and_the_bill(admin_client, monkeypatch):
    set_clock(monkeypatch, "2028-07-01T18:00:00+00:00")
    contractor = make_contractor(admin_client, license_expires_at="2028-07-10", email="oak@example.com")["id"]
    mail = catch_mail(monkeypatch)
    assert generate(admin_client, send_emails=True, default_contractor_fee="120")["emailed"] == 1
    # A set: the fake mailer also keeps the notice that the question took back.
    (to, body), = {(*to, body) for to, _, body in mail}
    assert to == "oak@example.com"
    for part in ("due for renewal on 10 Jul 2028", "Renewal Fee: $120.00", f"REN-CTR-{contractor}-2028"):
        assert part in body


def test_the_bills_are_counted_and_added_up_before_they_are_made(admin_client):
    sql("INSERT INTO contractor_licenses (license_number, business_name, email, license_expires_at) "
        "VALUES ('L-1', 'Fence Co', 'fence@example.com', CURRENT_DATE + 5), ('L-2', 'Deck Co', '', CURRENT_DATE + 5)")
    body = {"default_contractor_fee": "80.50"}
    mail_settings()
    question = admin_client.post("/api/permits/renewals/generate", json=body).json()["question"]
    assert question["title"] == "Create 2 renewal bills for $161.00 in all?"
    assert question["because"] == ["People emailed a notice of their bill: 1."]
    assert sql("SELECT (SELECT count(*) FROM municipal_bills), (SELECT count(*) FROM core_outbox)") == (0, 0)
    done = ok(agree(admin_client, "POST", "/api/permits/renewals/generate", json=body))
    assert (done["created_bills"], done["emailed"]) == (2, 1)
    # Nothing is left to bill, so there is nothing to ask.
    assert ok(admin_client.post("/api/permits/renewals/generate", json=body))["created_bills"] == 0
    # The nightly job has nobody to ask.
    sql("INSERT INTO contractor_licenses (license_number, business_name, license_expires_at) VALUES ('L-3', 'Dock Co', CURRENT_DATE + 5)")
    from app.modules.permits.renewals import run_recurring_renewals

    assert run_recurring_renewals()["created_bills"] == 1


def balance(permit):
    return permit["fee_summary"]["balance_due_cents"]


@pytest.mark.parametrize(("use", "cents"), [
    ({"fee_amount_cents": 8000, "fee_is_yearly": True}, 8000),
    ({"upfront_fee_cents": 12050}, 12050),
    ({"fee_amount_cents": 8000, "upfront_fee_cents": 0}, 0),
    ({"fee_amount_cents": None, "fee_note": "$150 + $100/hr"}, None),
    ({"is_active": False}, None),
])
def test_the_bill_and_the_renewal_ask_for_the_same_catalog_price(admin_client, applicant_client, use, cents):
    """The old permit cost $150, with an extra fee that is not part of renewing it."""
    billed, year = make_expiring_license(admin_client, applicant_client)
    renewed, _ = make_expiring_license(admin_client, applicant_client)
    sql("UPDATE permits SET fee_amount_cents = 15000")
    now_costs(billed, **use)
    now_costs(renewed, **use)
    asked = applicant_client.post(f"/api/permits/{renewed}/renew").json()
    online = agree(applicant_client, "POST", f"/api/permits/{renewed}/renew")
    if use.get("is_active") is False:
        assert online.status_code == 400
    else:
        listed = [line for line in asked["question"]["because"] if "listed fee" in line]
        assert listed == ([] if cents is None else [f"Its listed fee is ${cents / 100:.2f}."])
        assert balance(ok(online, 201)) == (cents or 0)
    generate(admin_client, default_license_fee="33")
    assert bills()[f"REN-LIC-{billed}-{year}"][0] == (3300 if cents is None else cents)


def test_a_license_priced_by_the_value_of_the_work_is_renewed_at_that_price(admin_client, applicant_client):
    billed, year = make_expiring_license(admin_client, applicant_client)
    renewed, _ = make_expiring_license(admin_client, applicant_client)
    sql("UPDATE permits SET estimated_value_cents = 800000")
    sql("UPDATE permit_types SET pricing_mode = 'valuation', state_surcharge_cents = 100")
    for license_id in (billed, renewed):
        now_costs(license_id, fee_amount_cents=None, upfront_fee_cents=None, requires_plans=True)
    cents = 14700 + 9555 + 400  # by the brackets a city starts with, 65% for plan review, and the state surcharge
    assert balance(ok(agree(applicant_client, "POST", f"/api/permits/{renewed}/renew"), 201)) == cents
    generate(admin_client)
    assert bills()[f"REN-LIC-{billed}-{year}"][0] == cents


def test_a_renewal_that_costs_nothing_is_not_left_unpaid(admin_client, applicant_client, monkeypatch):
    license_id, year = make_expiring_license(admin_client, applicant_client)
    now_costs(license_id, upfront_fee_cents=0)
    mail = catch_mail(monkeypatch)
    [item] = generate(admin_client, send_emails=True)["items"]
    assert item["payment_status"] == "paid"
    assert sql("SELECT payment_status FROM municipal_bills WHERE reference_number = %s", f"REN-LIC-{license_id}-{year}") == ("paid",)
    assert "Nothing is due for this renewal." in mail[0][2]
    assert "To pay" not in mail[0][2]


def test_a_renewal_already_billed_is_not_charged_again(admin_client, applicant_client, monkeypatch):
    license_id, year = make_expiring_license(admin_client, applicant_client)
    now_costs(license_id, upfront_fee_cents=8000)
    generate(admin_client)
    mail = catch_mail(monkeypatch)
    renewal = ok(agree(applicant_client, "POST", f"/api/permits/{license_id}/renew"), 201)
    reference = f"REN-LIC-{license_id}-{year}"
    assert balance(renewal) == 0
    assert f"The renewal fee is on bill {reference}" in "".join(body for _, _, body in mail)
    assert sql("SELECT note FROM permit_activity_log WHERE permit_id = %s AND action = 'Renewal Submitted'", renewal["id"])[0].endswith(
        f"The fee is on bill {reference}.")


def test_a_renewal_already_sent_in_is_not_billed(admin_client, applicant_client):
    license_id, _ = make_expiring_license(admin_client, applicant_client)
    now_costs(license_id, upfront_fee_cents=8000)
    assert balance(ok(agree(applicant_client, "POST", f"/api/permits/{license_id}/renew"), 201)) == 8000
    assert (generate(admin_client)["created_bills"], bills()) == (0, {})


@pytest.mark.parametrize(("status", "meta", "charged"), [
    ("paid", "{}", 0), ("waived", "{}", 0), ("refunded", "{}", 8000), ("waived", '{"waived_on_revocation": true}', 8000)])
def test_a_bill_that_was_undone_does_not_stand_for_the_fee(admin_client, applicant_client, status, meta, charged):
    license_id, _ = make_expiring_license(admin_client, applicant_client)
    now_costs(license_id, upfront_fee_cents=8000)
    make_expiring_license(admin_client, applicant_client)  # its bill says nothing about the other license
    generate(admin_client)
    sql("UPDATE municipal_bills SET payment_status = %s, statement_meta = %s::jsonb WHERE reference_number LIKE %s",
        status, meta, f"REN-LIC-{license_id}-%")
    assert balance(ok(agree(applicant_client, "POST", f"/api/permits/{license_id}/renew"), 201)) == charged
