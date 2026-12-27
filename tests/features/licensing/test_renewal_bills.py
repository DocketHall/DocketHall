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


def bills():
    from app.db import pool

    with pool.connection() as conn:
        return {r["reference_number"]: (r["amount_due_cents"], r["due_date"], r["bill_type"]) for r in
                conn.execute("SELECT reference_number, amount_due_cents, due_date, bill_type FROM municipal_bills").fetchall()}


def test_each_kind_is_billed_its_own_fee_once(admin_client, applicant_client, monkeypatch):
    license_id, year = make_expiring_license(admin_client, applicant_client)
    set_clock(monkeypatch, f"{year}-06-10T18:00:00+00:00")
    sql("UPDATE permits SET expires_at = %s, fee_amount = '$80.25' WHERE id = %s", f"{year}-06-20", license_id)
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
    assert question["title"] == "Create 2 renewal bill(s) for $161.00 in all?"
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
