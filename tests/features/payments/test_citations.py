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

"""Citations."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from app import payments
from app.db import pool


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _days_ago(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()

def _get_bill(client, bill_id: int) -> dict:
    with pool.connection() as conn:
        ref = conn.execute("SELECT reference_number FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()[0]
    return next(b for b in client.get("/api/payments/bills", params={"q": ref}).json() if b["id"] == bill_id)

def _save_fine(complaint: str, amount: str) -> None:
    with pool.connection() as conn, conn.transaction():
        payments.upsert_citation_bill(
            conn, complaint_number=complaint, property_address="1 Elm St", ordinance_section="4-2", amount_due=amount
        )

def _citation(complaint: str) -> tuple[int, str, list]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, amount_due, line_items FROM municipal_bills WHERE account_number = %s", (complaint,)
        ).fetchone()

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    res = client.post("/api/payments/bills", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def test_citation_contest_uphold_and_dismiss_workflow(admin_client, anon_client):
    # 1. Staff issues a municipal parking citation
    c1_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": "CIT-TEST-101",
            "payer_name": "Jordan Driver",
            "payer_email": "jordan@example.com",
            "service_address": "100 Main St",
            "description": "Overnight street parking",
            "amount_due": "50.00",
            "due_date": "2026-12-31",
        },
    )
    assert c1_res.status_code == 201, c1_res.text
    c1 = c1_res.json()
    assert c1["bill_type"] == "citation"
    assert c1["payment_status"] == "unpaid"

    # 2. Public lookup finds the citation by reference number
    pub = anon_client.get("/api/payments/bills/public-lookup?q=CIT-TEST-101&verify=driver")
    assert pub.status_code == 200, pub.text
    rows = pub.json()
    assert any(r["reference_number"] == "CIT-TEST-101" for r in rows)

    # 3. Recipient contests the citation online
    contest = anon_client.post(
        "/api/payments/public/bills/contest",
        json={
            "reference_number": "CIT-TEST-101",
            "verify": "driver",
            "reason": "Temporary permit was displayed on dashboard.",
        },
    )
    assert contest.status_code == 200, contest.text

    # Verify dispute_status is now 'contested'
    listed = admin_client.get("/api/payments/bills?bill_type=citation")
    assert listed.status_code == 200, listed.text
    found = next(b for b in listed.json() if b["id"] == c1["id"])
    assert found["dispute_status"] == "contested"
    assert "Temporary permit" in found["dispute_notes"]

    # 4. Hearing officer upholds with reduced fine ($25.00)
    uphold = admin_client.patch(
        f"/api/payments/bills/{c1['id']}",
        json={
            "dispute_status": "upheld",
            "dispute_notes": "Fine reduced to $25 after hearing.",
            "amount_due": "25.00",
        },
    )
    assert uphold.status_code == 200, uphold.text
    u_data = uphold.json()
    assert u_data["dispute_status"] == "upheld"
    assert u_data["amount_due"] == "$25.00"

    # 5. Second citation contested and dismissed/voided
    c2_res = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": "CIT-TEST-102",
            "payer_name": "Sam Resident",
            "description": "Signage obscured",
            "amount_due": "40.00",
            "due_date": "2026-12-31",
        },
    )
    assert c2_res.status_code == 201, c2_res.text
    c2_id = c2_res.json()["id"]

    dismiss = admin_client.patch(
        f"/api/payments/bills/{c2_id}",
        json={
            "dispute_status": "dismissed",
            "payment_status": "waived",
            "dispute_notes": "Dismissed — sign was missing.",
        },
    )
    assert dismiss.status_code == 200, dismiss.text
    d_data = dismiss.json()
    assert d_data["dispute_status"] == "dismissed"
    assert d_data["payment_status"] == "waived"


def test_resaving_a_complaint_keeps_late_fees_and_hearing_adjustments(admin_client):
    complaint = f"CMP-{_uid()}"
    _save_fine(complaint, "50")
    bill_id, amount, _ = _citation(complaint)
    assert amount == "$50.00"
    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"due_date": _days_ago(5), "service_address": "2 Elm St"})
    admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "10.00"})
    assert _citation(complaint)[1] == "$60.00"

    _save_fine(complaint, "$50.00")
    assert _citation(complaint)[1] == "$60.00"
    assert _get_bill(admin_client, bill_id)["service_address"] == "2 Elm St"

    _save_fine(complaint, "75")
    _, amount, items = _citation(complaint)
    assert amount == "$85.00"
    assert [i["amount"] for i in items] == ["$75.00", "$10.00"]

    admin_client.patch(f"/api/payments/bills/{bill_id}", json={"amount_due": "25.00"})
    _save_fine(complaint, "75")
    assert _citation(complaint)[1] == "$25.00"


def test_citation_receipt_is_not_a_utility_statement(monkeypatch):
    from app.payments import pdf_and_reconciliation as pdf

    monkeypatch.setattr(pdf, "_render_utility_statement_pdf", lambda _b: pytest.fail("rendered as a utility statement"))
    bill = {"reference_number": "CIT-1", "bill_type": "citation", "payment_status": "unpaid", "amount_due": "$5.00",
            "statement_meta": {"citation_fine_cents": 500}}
    assert pdf._render_bill_pdf(bill).startswith(b"%PDF")


def test_contested_filter_and_paging_reach_older_bills(admin_client):
    bill = _create_bill(admin_client)
    admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"dispute_status": "contested"})
    newer = _create_bill(admin_client)
    rows = admin_client.get("/api/payments/bills?bill_type=citation&dispute_status=contested").json()
    assert bill["id"] in [b["id"] for b in rows]
    assert {b["dispute_status"] for b in rows} == {"contested"}
    first = admin_client.get("/api/payments/bills?limit=1").json()
    second = admin_client.get("/api/payments/bills?limit=1&offset=1").json()
    assert (first[0]["id"], second[0]["id"]) == (newer["id"], bill["id"])
