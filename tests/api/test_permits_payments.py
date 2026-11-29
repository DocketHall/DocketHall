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

"""Phase 3 API tests: permits, Property & Parcel Profile, inspections, and payments/GL reconciliation."""

import uuid


def test_permits_public_and_admin_reads_and_exports(anon_client, applicant_client, admin_client):
    assert anon_client.get("/api/permits/public/catalog").status_code == 200
    assert anon_client.get("/api/permits/parcels").status_code in (401, 403)
    assert applicant_client.get("/api/permits/reports/summary").status_code == 403

    for path in (
        "/api/permits",
        "/api/permits/parcels",
        "/api/permits/parcels/map",
        "/api/permits/contractors",
        "/api/permits/compliance-programs",
        "/api/permits/inspections/queue",
        "/api/permits/reports/summary",
        "/api/permits/link-candidates",
    ):
        res = admin_client.get(path)
        assert res.status_code == 200, f"{path} failed: {res.status_code} {res.text}"

    csv_res = admin_client.get("/api/permits/export.csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers.get("content-type", "")

    rep_csv = admin_client.get("/api/permits/reports/summary.csv")
    assert rep_csv.status_code == 200
    assert "text/csv" in rep_csv.headers.get("content-type", "")


def test_parcel_crud_and_property_profile(admin_client):
    pid = f"P-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/permits/parcels",
        json={"parcel_id": pid, "address": "100 Civic Way", "owner_name": "City Test"},
    )
    assert created.status_code == 201, created.text
    parcel_pk = created.json()["id"]

    profile = admin_client.get(f"/api/permits/parcels/profile?parcel_id={pid}")
    assert profile.status_code == 200
    assert profile.json().get("parcel", {}).get("parcel_id") == pid

    assert admin_client.delete(f"/api/permits/parcels/{parcel_pk}").status_code in (200, 204)


def test_payments_bills_and_gl_reconciliation(anon_client, applicant_client, admin_client):
    assert anon_client.get("/api/payments/config").status_code == 200
    assert anon_client.get("/api/payments/bills/public-lookup?q=UTIL").status_code == 200
    assert anon_client.get("/api/payments/reconciliation").status_code in (401, 403)
    assert applicant_client.get("/api/payments/reconciliation").status_code == 403

    assert admin_client.get("/api/payments/bills").status_code == 200
    assert admin_client.get("/api/payments/reconciliation").status_code == 200

    tpl = admin_client.get("/api/payments/bills/import-template.csv")
    assert tpl.status_code == 200
    assert "text/csv" in tpl.headers.get("content-type", "")

    rec_csv = admin_client.get("/api/payments/reconciliation.csv")
    assert rec_csv.status_code == 200
    assert "text/csv" in rec_csv.headers.get("content-type", "")


def test_doli_quarterly_and_annual_permit_report(admin_client, applicant_client):
    from datetime import datetime, timezone

    yr = datetime.now(timezone.utc).year
    catalog = applicant_client.get("/api/permits/public/catalog")
    assert catalog.status_code == 200
    types = catalog.json().get("types") or catalog.json().get("permit_types") or []
    uses = catalog.json().get("uses") or []
    assert types and uses
    ptype_id = types[0]["id"]
    matching_uses = [u for u in uses if u.get("permit_type_id") in (None, ptype_id)] or uses
    puse_id = matching_uses[0]["id"]
    ptype_id = matching_uses[0].get("permit_type_id") or ptype_id

    # Create and issue a permit with valuation, fee, and contractor info
    app = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Test Resident",
            "applicant_email": "resident@example.com",
            "property_address": "107 Birchwood Ave",
            "description": "Re-Roof",
            "estimated_value": "7875.00",
            "contractor_name": "Ringsak Roofing",
            "contractor_license": "BC-12345",
            "accepted_terms": True,
        },
    )
    assert app.status_code == 201, app.text
    pid = app.json()["id"]

    upd = admin_client.patch(
        f"/api/permits/{pid}",
        json={"status": "issued", "fee_amount": "153.25", "payment_status": "paid"},
    )
    assert upd.status_code == 200, upd.text

    # Annual JSON
    ann = admin_client.get(f"/api/permits/reports/doli?year={yr}")
    assert ann.status_code == 200, ann.text
    data = ann.json()
    assert data["period_label"] == f"{yr} Annual"
    row = next((r for r in data["rows"] if r["contractor_name"] == "Ringsak Roofing"), None)
    assert row is not None
    assert row["valuation"] == 7875.0
    assert row["city_fee"] == 153.25
    assert row["city_fee_75"] == 114.94
    assert row["surcharge"] == 3.94

    # Quarterly CSV
    q_now = (datetime.now(timezone.utc).month - 1) // 3 + 1
    csv_res = admin_client.get(f"/api/permits/reports/doli.csv?year={yr}&quarter={q_now}")
    assert csv_res.status_code == 200, csv_res.text
    assert "text/csv" in csv_res.headers.get("content-type", "")
    assert "Ringsak Roofing" in csv_res.text
    assert "Totals" in csv_res.text

    # Update configurable split & columns
    cfg_res = admin_client.put(
        "/api/permits/reports/doli/config",
        json={
            "city_fee_split": 0.80,
            "plan_check_split": 0.50,
            "surcharge_rate": 0.001,
            "include_valuation": True,
            "include_city_fee_split": True,
            "include_plan_check": False,
            "include_plan_check_split": False,
            "include_surcharge": True,
            "include_paid": True,
        },
    )
    assert cfg_res.status_code == 200, cfg_res.text
    ann2 = admin_client.get(f"/api/permits/reports/doli?year={yr}")
    assert ann2.status_code == 200
    row2 = next((r for r in ann2.json()["rows"] if r["contractor_name"] == "Ringsak Roofing"), None)
    assert row2["city_fee_75"] == 122.6  # 153.25 * 0.80
    assert row2["surcharge"] == 7.88  # 7875 * 0.001

    csv2 = admin_client.get(f"/api/permits/reports/doli.csv?year={yr}")
    assert csv2.status_code == 200
    assert "City Fee (0.8)" in csv2.text
    assert "Plan Ck." not in csv2.text
