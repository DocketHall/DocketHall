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

"""A revoked renewal is final: only staff can start another, and the city stops asking for its fee."""

from tests.support.payments import ok, sql
from tests.support.permits import make_expiring_license
from tests.support.questions import agree

REFUSAL = "The renewal of this permit was revoked. Contact City Hall to renew it."


def billed_license(admin, applicant):
    """A license that is due, with its renewal bill and a renewal the holder sent in."""
    permit_id, year = make_expiring_license(admin, applicant)
    ok(agree(admin, "POST", "/api/permits/renewals/generate", json={"send_emails": False}))
    renewal = ok(agree(applicant, "POST", f"/api/permits/{permit_id}/renew"), 201)
    return permit_id, f"REN-LIC-{permit_id}-{year}", renewal


def bill_status(reference):
    return sql("SELECT payment_status FROM municipal_bills WHERE reference_number = %s", reference)[0]


def upcoming(admin):
    return [i["source_id"] for i in ok(admin.get("/api/permits/renewals/upcoming"))["items"] if i["category"] == "business_license"]


def revoke(permit):
    from app.db import pool
    from app.modules.permits.status.sold_permits import revoke_sold_permit

    with pool.connection() as conn, conn.transaction():
        revoke_sold_permit(conn, permit["id"], actor="admin", refund_cents=0, method="", reference="", source="Reservation")


def listed(applicant, permit_id):
    [found] = [p for p in ok(applicant.get("/api/permits/mine")) if p["id"] == permit_id]
    return found["renewal_revoked"]


def test_after_a_revoked_renewal_only_staff_can_renew_and_the_fee_is_waived(admin_client, applicant_client):
    permit_id, reference, renewal = billed_license(admin_client, applicant_client)
    assert listed(applicant_client, permit_id) is False
    revoke(renewal)

    assert bill_status(reference) == "waived"
    [summary] = sql("SELECT array_agg(summary) FROM core_audit_log WHERE action = 'bill.waived'")[0]
    assert summary == f"{reference}: waived, the renewal of this license was revoked"
    assert listed(applicant_client, permit_id) is True
    assert permit_id not in upcoming(admin_client)
    refused = agree(applicant_client, "POST", f"/api/permits/{permit_id}/renew")
    assert (refused.status_code, refused.json()["detail"]) == (403, REFUSAL)
    ok(agree(admin_client, "POST", f"/api/permits/{permit_id}/renew"), 201)


def test_a_cancelled_renewal_leaves_the_license_due(admin_client, applicant_client):
    permit_id, reference, renewal = billed_license(admin_client, applicant_client)
    sql("UPDATE permits SET status = 'cancelled' WHERE id = %s", renewal["id"])
    assert listed(applicant_client, permit_id) is False
    assert permit_id in upcoming(admin_client)
    assert bill_status(reference) == "unpaid"
    ok(agree(applicant_client, "POST", f"/api/permits/{permit_id}/renew"), 201)


def test_revoking_a_license_waives_the_bill_to_renew_it(admin_client, applicant_client):
    permit_id, reference, _ = billed_license(admin_client, applicant_client)
    revoke({"id": permit_id})
    assert bill_status(reference) == "waived"


def test_a_revoked_renewal_does_not_block_renewing_another_license(admin_client, applicant_client):
    revoked_id, _, renewal = billed_license(admin_client, applicant_client)
    revoke(renewal)
    other_id, _, other_renewal = billed_license(admin_client, applicant_client)
    sql("UPDATE permits SET status = 'cancelled' WHERE id = %s", other_renewal["id"])
    assert listed(applicant_client, revoked_id) is True
    assert listed(applicant_client, other_id) is False
    ok(agree(applicant_client, "POST", f"/api/permits/{other_id}/renew"), 201)
