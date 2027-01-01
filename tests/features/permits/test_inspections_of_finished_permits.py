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

"""A revoked or denied permit sends nobody to its site."""

import pytest
from tests.support.days import day
from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree


def with_visits(admin, applicant):
    """An issued permit with one inspection done and one to come."""
    permit = make_permit(admin, applicant)
    sql("UPDATE permits SET status = 'issued' WHERE id = %s", permit["id"])
    url = f"/api/permits/{permit['id']}/inspections"
    ok(admin.post(url, json={"inspection_type": "Footing", "result": "passed"}), 201)
    ok(admin.post(url, json={"inspection_type": "Final", "scheduled_date": day()}), 201)
    return permit


def results(admin, permit):
    found = ok(admin.get(f"/api/permits/{permit['id']}"))
    return {i["inspection_type"]: i["result"] for i in found["inspections"]}


def queued(admin, permit):
    return [i["inspection_type"] for i in ok(admin.get("/api/permits/inspections/queue")) if i["permit_id"] == permit["id"]]


def revoke(permit):
    from app.db import pool
    from app.modules.permits.status.sold_permits import revoke_sold_permit

    with pool.connection() as conn, conn.transaction():
        revoke_sold_permit(conn, permit["id"], actor="admin", refund_cents=0, method="", reference="", source="Reservation")


def deny(admin, permit):
    ok(agree(admin, "PATCH", f"/api/permits/{permit['id']}", json={"status": "denied", "review_notes": "Not allowed here."}))


@pytest.mark.parametrize("status", ["revoked", "denied"])
def test_scheduled_inspections_are_cancelled_and_kept(admin_client, applicant_client, status):
    permit, other = with_visits(admin_client, applicant_client), with_visits(admin_client, applicant_client)
    assert queued(admin_client, permit) == ["Final"]
    if status == "revoked":
        revoke(permit)
    else:
        deny(admin_client, permit)
    assert queued(admin_client, permit) == []
    assert results(admin_client, permit) == {"Footing": "passed", "Final": "cancelled"}
    assert queued(admin_client, other) == ["Final"]
    assert ok(admin_client.get(f"/api/permits/{other['id']}"))["status"] == "issued"
    note = f"Final -> cancelled (permit {status})"
    assert sql("SELECT actor_username FROM permit_activity_log WHERE permit_id = %s AND note = %s", permit["id"], note)[0] == "admin"
    assert sql("SELECT 1 FROM core_audit_log WHERE action = 'permits.inspection_updated' AND summary = %s", note)


def test_closing_a_permit_leaves_its_final_inspection(admin_client, applicant_client):
    permit = with_visits(admin_client, applicant_client)
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "closed"}, reason="Seen from the road"))
    assert queued(admin_client, permit) == ["Final"]
