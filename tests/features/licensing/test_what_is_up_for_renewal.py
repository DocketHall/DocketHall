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

"""Which licenses, programs and registrations are listed, billed and mailed as due."""

from datetime import date, timedelta

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, make_contractor, make_expiring_license
from tests.support.questions import agree

URL = "/api/permits/renewals"
SOON = (date.today() + timedelta(days=10)).isoformat()


def due(admin):
    return ok(admin.get(f"{URL}/upcoming"))


def add_program(admin, **over):
    body = {"property_address": "12 Elm St", "next_inspection_date": SOON, **over}
    return ok(admin.post("/api/permits/compliance-programs", json=body), 201)["id"]


def test_the_summary_counts_each_kind(admin_client, applicant_client):
    make_expiring_license(admin_client, applicant_client)
    add_program(admin_client)
    make_contractor(admin_client, license_expires_at=SOON)
    assert due(admin_client)["summary"] == {"total": 3, "business_licenses": 1, "compliance_programs": 1, "contractors": 1}


def test_a_construction_permit_is_not_renewed_yearly(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = 'issued', expires_at = %s WHERE id = %s", SOON, permit["id"])
    assert due(admin_client)["items"] == []


def test_a_license_that_came_with_a_purchase_is_not_listed(admin_client, applicant_client, monkeypatch):
    from app.modules.permits.renewals import renewing as renewals

    sold, _ = make_expiring_license(admin_client, applicant_client)
    kept, _ = make_expiring_license(admin_client, applicant_client)
    monkeypatch.setattr(renewals, "permits_sold_by_modules", lambda conn: {sold})
    assert [i["source_id"] for i in due(admin_client)["items"]] == [kept]


@pytest.mark.parametrize("status", ["inactive", "suspended", "non_compliant"])
def test_a_program_that_is_not_active_is_not_listed(admin_client, status):
    add_program(admin_client, status=status)
    assert due(admin_client)["items"] == []


def test_bills_can_be_made_without_mailing_anyone(admin_client, monkeypatch):
    make_contractor(admin_client, license_expires_at=SOON, email="oak@example.com")
    mail = catch_mail(monkeypatch)
    made = ok(agree(admin_client, "POST", f"{URL}/generate", json={"send_emails": False}))
    assert (made["created_bills"], made["emailed"], mail) == (1, 0, [])


def test_the_scheduled_run_bills_nothing_in_the_demo(admin_client, monkeypatch):
    from app.modules.permits.renewals.renewing import run_recurring_renewals

    make_contractor(admin_client, license_expires_at=SOON)
    monkeypatch.setenv("DEMO_MODE", "true")
    result = run_recurring_renewals(send_emails=False)
    assert (result["total_upcoming"], result["created_bills"]) == (0, 0)
    assert sql("SELECT count(*) FROM municipal_bills")[0] == 0


@pytest.mark.parametrize("fee", ["1e3", "1_000", "+5", "100.005"])
def test_a_fee_that_is_not_a_plain_dollar_amount_is_refused(fee):
    from app.modules.permits.renewals.renewing import RenewalsGenerateIn

    with pytest.raises(ValueError, match="Enter a dollar amount, such as"):
        RenewalsGenerateIn(default_contractor_fee=fee)
