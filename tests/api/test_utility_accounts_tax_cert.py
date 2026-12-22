"""API tests for utility account transfers, balance sync, percentage late fees, and year-end tax certification."""


def test_utility_account_transfer_and_application_flow(admin_client, applicant_client):
    # 1. Create initial active account for Meter M-100 at 10 Elm St
    r1 = admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": "U-ELM-1",
            "customer_name": "Alice Seller",
            "service_address": "10 Elm St",
            "parcel_id": "PAR-10-ELM",
            "meter_id": "M-100",
            "last_read_value": 1200,
        },
    )
    assert r1.status_code == 201, r1.text
    a1 = r1.json()
    assert a1["status"] == "active"
    assert a1["parcel_id"] == "PAR-10-ELM"

    # 2. Transfer account when house changes hands
    tr = admin_client.post(
        f"/api/utilities/accounts/{a1['id']}/transfer",
        json={
            "new_customer_name": "Bob Buyer",
            "new_customer_email": "bob@example.com",
            "new_account_number": "U-ELM-2",
            "final_read_value": 1350,
            "final_read_date": "2026-11-01",
        },
    )
    assert tr.status_code == 201, tr.text
    a2 = tr.json()["new_account"]
    assert a2["account_number"] == "U-ELM-2"
    assert a2["status"] == "active"
    assert a2["meter_id"] == "M-100"
    assert a2["last_read_value"] == 1350.0
    assert a2["previous_balance"] == 0.0
    assert a2["transferred_from_account_id"] == a1["id"]

    # 3. Resident applies for service -> pending -> staff approves -> closes Bob's account
    app_r = applicant_client.post(
        "/api/utilities/accounts/apply",
        json={
            "customer_name": "Carol Next",
            "service_address": "10 Elm St",
            "parcel_id": "PAR-10-ELM",
            "meter_id": "M-100",
        },
    )
    assert app_r.status_code == 201, app_r.text
    app_acct = app_r.json()
    assert app_acct["status"] == "pending"

    appr = admin_client.post(f"/api/utilities/accounts/{app_acct['id']}/approve?confirm_close_existing=true")
    assert appr.status_code == 200, appr.text
    assert appr.json()["status"] == "active"
    assert appr.json()["transferred_from_account_id"] == a2["id"]


def test_utility_partial_payment_late_fee_carryover_and_tax_certification(admin_client):
    # Configure city rates + percentage late fee + tax cert admin fee
    cfg = admin_client.put(
        "/api/utilities/settings",
        json={
            "utility_name": "City of Oakridge Water",
            "late_fee_mode": "percent",
            "late_penalty_pct": 10.0,
            "late_fee_grace_days": 0,
            "tax_cert_min_balance": 10.0,
            "tax_cert_admin_fee": 25.0,
            "tax_cert_county_name": "Washington County",
            "water_rate_per_unit": 10.0,
            "water_unit_divisor": 1000.0,
        },
    )
    assert cfg.status_code == 200, cfg.text

    acct_r = admin_client.post(
        "/api/utilities/accounts",
        json={
            "account_number": "U-TAX-1",
            "customer_name": "Delinquent Owner",
            "service_address": "99 Maple Ave",
            "parcel_id": "PAR-99-MAPLE",
            "meter_id": "M-999",
        },
    )
    assert acct_r.status_code == 201, acct_r.text
    acct_id = acct_r.json()["id"]

    # Generate past-due bill ($100.00 water for 10,000 gal)
    b1 = admin_client.post(
        "/api/utilities/generate-bill",
        json={
            "account_id": acct_id,
            "due_date": "2025-01-15",
            "meter_readings": [{"meter_id": "M-999", "prev_read": 0, "cur_read": 10000}],
        },
    )
    assert b1.status_code == 201, b1.text
    bill = b1.json()
    assert bill["amount_due"] == "$100.00"

    # Partial payment of $40.00 -> balance drops to $60.00
    pay = admin_client.post(
        f"/api/payments/bills/{bill['id']}/record-payment",
        json={"payment_amount": "40.00", "payment_method": "check", "payment_ref": "CHK-101"},
    )
    assert pay.status_code == 200, pay.text
    assert pay.json()["payment_status"] == "partial"

    accts = admin_client.get("/api/utilities/accounts").json()
    u_tax = next(a for a in accts if a["account_number"] == "U-TAX-1")
    assert u_tax["previous_balance"] == 60.0

    # Apply 10% late fee on remaining $60.00 -> +$6.00 => $66.00 balance
    lf = admin_client.post("/api/utilities/apply-late-fees?send_emails=false")
    assert lf.status_code == 200, lf.text
    assert lf.json()["applied"] >= 1

    accts2 = admin_client.get("/api/utilities/accounts").json()
    u_tax2 = next(a for a in accts2 if a["account_number"] == "U-TAX-1")
    assert u_tax2["previous_balance"] == 66.0

    # Generate next bill -> carries forward $66.00 + $50.00 new charges = $116.00
    b2 = admin_client.post(
        "/api/utilities/generate-bill",
        json={
            "account_id": acct_id,
            "due_date": "2026-12-31",
            "meter_readings": [{"meter_id": "M-999", "prev_read": 10000, "cur_read": 15000}],
        },
    )
    assert b2.status_code == 201, b2.text
    assert b2.json()["amount_due"] == "$116.00"

    # Year-end tax certification list, CSV, PDF, and certify action
    tc = admin_client.get("/api/utilities/tax-certification?year=2026")
    assert tc.status_code == 200, tc.text
    row = next(it for it in tc.json()["items"] if it["account_number"] == "U-TAX-1")
    assert row["utility_balance"] == 116.0
    assert row["admin_fee"] == 25.0
    assert row["total_certified"] == 141.0

    csv_r = admin_client.get("/api/utilities/tax-certification.csv?year=2026")
    assert csv_r.status_code == 200
    assert "U-TAX-1" in csv_r.text

    pdf_r = admin_client.get("/api/utilities/tax-certification.pdf?year=2026")
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF-")

    cert = admin_client.post("/api/utilities/tax-certification/certify?year=2026")
    assert cert.status_code == 200
    assert cert.json()["certified_count"] >= 1

    # Balance on utility ledger is now 0.00 after certification to property taxes
    accts3 = admin_client.get("/api/utilities/accounts").json()
    u_tax3 = next(a for a in accts3 if a["account_number"] == "U-TAX-1")
    assert u_tax3["previous_balance"] == 0.0
    assert u_tax3["tax_certified_year"] == 2026
