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

"""What must be settled before a permit closes: the balance and the as-built survey."""

from __future__ import annotations
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree



def test_dynamic_fee_seeding_auto_issue_and_close_balance_gate(admin_client, applicant_client):
    # Create a fixed_instant permit type with base fee ($150) + MN surcharge ($1) + auto-issue
    pt_res = admin_client.post(
        "/api/permits/admin/types",
        json={
            "name": "Mechanical Instant Test",
            "sort_order": 1000,  # other tests take the first catalog entry
            "pricing_mode": "fixed_instant",
            "base_fee_cents": 15000,
            "state_surcharge_cents": 100,
            "auto_issue_on_payment": True,
        },
    )
    assert pt_res.status_code == 201, pt_res.text
    pt = pt_res.json()
    assert pt["pricing_mode"] == "fixed_instant"
    assert pt["base_fee_cents"] == 15000
    assert pt["state_surcharge_cents"] == 100
    assert pt["auto_issue_on_payment"] is True

    pu_res = admin_client.post(
        "/api/permits/admin/uses",
        json={"permit_type_id": pt["id"], "name": "Furnace Replacement", "fee_amount": "$151.00", "sort_order": 1000},
    )
    assert pu_res.status_code == 201, pu_res.text
    puse_id = pu_res.json()["id"]

    # 1. Applicant submits permit -> base_permit + state_surcharge are automatically seeded
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": pt["id"],
            "permit_use_id": puse_id,
            "applicant_name": "Alex Homeowner",
            "applicant_email": "alex@example.com",
            "property_address": "456 Birch Ave",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    p = sub.json()
    pid = p["id"]
    assert p["status"] == "submitted"
    assert p["fee_summary"]["fees_assessed_cents"] == 15100
    assert p["fee_summary"]["balance_due_cents"] == 15100
    cats = {e["category"] for e in p["fee_entries"]}
    assert {"base_permit", "state_surcharge"}.issubset(cats)

    # 2. Recording full payment auto-issues the fixed_instant permit immediately
    pay = admin_client.post(
        f"/api/permits/{pid}/fees",
        json={
            "entry_type": "payment",
            "description": "Online / Counter Payment",
            "amount_dollars": 151.00,
            "payment_method": "Card",
        },
    )
    assert pay.status_code == 201, pay.text
    assert pay.json()["status"] == "issued"
    assert pay.json()["fee_summary"]["balance_due_cents"] == 0

    # 3. Clerk adds a consultant fee -> balance due becomes $50.00; closing asks first
    cons = admin_client.post(
        f"/api/permits/{pid}/fees",
        json={
            "entry_type": "fee",
            "category": "consultant",
            "description": "Engineering Plan Review",
            "amount_dollars": 50.00,
        },
    )
    assert cons.status_code == 201, cons.text
    assert cons.json()["fee_summary"]["balance_due_cents"] == 5000
    cons_id = next(e["id"] for e in cons.json()["fee_entries"] if e["category"] == "consultant")

    blocked_close = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert blocked_close.status_code == 409
    assert "A balance of $50.00 is unpaid." in blocked_close.json()["detail"]

    # Adjust consultant fee amount via PATCH, then close with a written reason
    adj = agree(admin_client, "PATCH", f"/api/permits/{pid}/fees/{cons_id}",
        json={"amount_dollars": 75.00, "description": "Revised Engineering Review"},
    )
    assert adj.status_code == 200, adj.text
    assert adj.json()["fee_summary"]["balance_due_cents"] == 7500

    ok_close = agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"status": "closed"}, reason="Written off")
    assert ok_close.status_code == 200, ok_close.text
    assert ok_close.json()["status"] == "closed"


def test_as_built_requirement_and_signoff_workflow(admin_client, applicant_client):
    pt_res = admin_client.post(
        "/api/permits/admin/types",
        json={
            "name": "Shoreland Grading Test",
            "requires_as_built": True,
            "as_built_requirements_text": "Submit final grade elevations and impervious surface totals.",
            "as_built_approver_role": "city_engineer",
        },
    )
    assert pt_res.status_code == 201, pt_res.text
    pt = pt_res.json()
    assert pt["requires_as_built"] is True

    pu_res = admin_client.post(
        "/api/permits/admin/uses",
        json={"permit_type_id": pt["id"], "name": "Shoreland Grading"},
    )
    assert pu_res.status_code == 201, pu_res.text

    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": pt["id"],
            "permit_use_id": pu_res.json()["id"],
            "applicant_name": "Pat Owner",
            "applicant_email": "pat@example.com",
            "property_address": "789 Lake Rd",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]
    assert sub.json()["as_built_status"] == "not_required"

    # Issuing triggers as_built_status = pending_submission
    issued = admin_client.patch(f"/api/permits/{pid}", json={"status": "issued"})
    assert issued.status_code == 200, issued.text
    assert issued.json()["as_built_status"] == "pending_submission"

    # Closing before As-Built approval is blocked
    blocked = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert blocked.status_code == 400
    assert "As-Built" in blocked.json()["detail"]

    # Applicant uploads As-Built -> transitions to under_review
    up = applicant_client.post(
        f"/api/permits/{pid}/documents",
        data={"doc_category": "As-Built", "title": "Final As-Built Survey"},
        files={"file": ("as_built.pdf", small_pdf("asbuilt"), "application/pdf")},
    )
    assert up.status_code == 201, up.text
    assert up.json()["as_built_status"] == "under_review"

    # Gavel surfaces As-Built Review
    gavel = admin_client.get("/api/notifications/pending").json()["items"]
    assert any(it["key"] == f"permit-as-built-{pid}" for it in gavel)

    # Request revisions -> revision_requested
    rev = agree(admin_client, "POST",
        f"/api/permits/{pid}/as-built/review",
        json={"action": "request_revisions", "notes": "Missing culvert invert elevation"},
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["as_built_status"] == "revision_requested"

    # Approve As-Built -> approved; closing now succeeds
    app = agree(admin_client, "POST",
        f"/api/permits/{pid}/as-built/review",
        json={"action": "approve", "notes": "Verified elevations"},
    )
    assert app.status_code == 200, app.text
    assert app.json()["as_built_status"] == "approved"
    assert app.json()["as_built_approved_by"] != ""

    closed = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
