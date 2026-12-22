"""API tests for municipal citations: creation, public lookup, online contesting, and hearing resolution."""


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
