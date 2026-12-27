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

"""A revoked contractor is not asked to pay for a registration renewal."""

from tests.support.payments import make_bill, ok, sql
from tests.support.permits import make_contractor
from tests.support.questions import agree


def renewal_bill(admin, contractor, year=2099, **over):
    return make_bill(admin, bill_type="license", reference_number=f"REN-CTR-{contractor['id']}-{year}", **over)


def state(bill):
    return tuple(sql("SELECT payment_status, amount_paid_cents, statement_meta ? 'waived_on_revocation' "
                     "FROM municipal_bills WHERE id = %s", bill["id"]))


def set_status(admin, contractor, status):
    ok(agree(admin, "PATCH", f"/api/permits/contractors/{contractor['id']}", json={"status": status}))


def audited(action, bill):
    """The (summary, actor) of each audit entry of this kind about the bill."""
    found = sql("SELECT COALESCE(array_agg(ARRAY[summary, actor_username] ORDER BY id), '{}') FROM core_audit_log "
                "WHERE action = %s AND target_id = %s", action, str(bill["id"]))
    return found[0]


def pay(admin, bill, dollars):
    ok(admin.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": dollars}))


def test_revoking_waives_open_renewal_bills_and_reinstating_opens_them(admin_client):
    contractor, other = make_contractor(admin_client), make_contractor(admin_client)
    unpaid, part = renewal_bill(admin_client, contractor, 2098), renewal_bill(admin_client, contractor, 2099)
    paid = renewal_bill(admin_client, contractor, 2097)
    theirs = renewal_bill(admin_client, other)
    nothing_paid, paid_late = renewal_bill(admin_client, contractor, 2095), renewal_bill(admin_client, contractor, 2096)
    sql("UPDATE municipal_bills SET amount_paid_cents = 0 WHERE id = %s", nothing_paid["id"])
    pay(admin_client, part, "40.00")
    pay(admin_client, paid, "100.00")

    set_status(admin_client, contractor, "suspended")
    assert state(unpaid)[0] == "unpaid"

    set_status(admin_client, contractor, "revoked")
    set_status(admin_client, contractor, "revoked")
    assert state(unpaid) == ("waived", None, True)
    assert state(part) == ("waived", 4000, True)
    assert state(paid) == ("paid", 10000, False)
    assert state(theirs)[0] == "unpaid"
    [[summary, actor]] = audited("bill.waived", part)
    assert actor == "admin" and summary.endswith("registration is revoked; $40.00 already paid stays recorded")
    [[summary, _]] = audited("bill.waived", unpaid)
    assert summary.endswith("registration is revoked")

    # A payment that was already on its way can settle a waived bill. Reinstating must not open it again.
    sql("UPDATE municipal_bills SET payment_status = 'paid', amount_paid_cents = 10000 WHERE id = %s", paid_late["id"])
    set_status(admin_client, other, "revoked")
    set_status(admin_client, contractor, "active")
    assert state(theirs)[0] == "waived"
    assert state(paid_late)[0] == "paid"
    assert state(nothing_paid) == ("unpaid", 0, False)
    assert state(unpaid) == ("unpaid", None, False)
    assert state(part) == ("partial", 4000, False)
    assert state(paid) == ("paid", 10000, False)
    assert len(audited("bill.reopened", unpaid)) == 1
    assert contractor_status(contractor) == "active"


def contractor_status(contractor):
    return sql("SELECT status FROM contractor_licenses WHERE id = %s", contractor["id"])[0]


def test_a_waiver_that_staff_made_stays(admin_client):
    contractor = make_contractor(admin_client)
    by_staff, reopened = renewal_bill(admin_client, contractor, 2098), renewal_bill(admin_client, contractor, 2099)
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{by_staff['id']}", json={"payment_status": "waived"}))
    set_status(admin_client, contractor, "revoked")
    ok(agree(admin_client, "POST", f"/api/payments/bills/{reopened['id']}/reopen", reason="Owed anyway"))
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{reopened['id']}", json={"payment_status": "waived"}))
    set_status(admin_client, contractor, "active")
    assert state(by_staff)[0] == "waived"
    assert state(reopened)[0] == "waived"


def test_a_spreadsheet_that_revokes_waives_the_bills_too(admin_client):
    contractor = make_contractor(admin_client)
    bill = renewal_bill(admin_client, contractor)

    def upload(status):
        sheet = f"license_number,business_name,status\n{contractor['license_number']},Oakridge Builders,{status}\n"
        ok(agree(admin_client, "POST", "/api/permits/contractors/import-csv", files={"file": ("c.csv", sheet, "text/csv")}))

    upload("revoked")
    assert state(bill)[0] == "waived"
    upload("")
    assert state(bill)[0] == "waived"
    upload("active")
    assert state(bill)[0] == "unpaid"


def test_generating_renewals_bills_no_revoked_contractor_and_payment_leaves_status(admin_client):
    contractor = make_contractor(admin_client, email="a@example.com")
    sql("UPDATE contractor_licenses SET license_expires_at = CURRENT_DATE + 10, status = 'revoked' WHERE id = %s", contractor["id"])
    bill = renewal_bill(admin_client, contractor, 2000)
    ok(agree(admin_client, "POST", "/api/permits/renewals/generate", json={"send_emails": False}))
    assert sql("SELECT count(*) FROM municipal_bills WHERE reference_number LIKE %s", f"REN-CTR-{contractor['id']}-%")[0] == 1
    pay(admin_client, bill, "100.00")
    assert contractor_status(contractor) == "revoked"
