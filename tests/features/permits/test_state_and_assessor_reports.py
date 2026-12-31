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

"""The DOLI, assessor and inspector reports."""

from __future__ import annotations

import pytest
from app.values.civic_time import city_now
from tests.support.days import day
from tests.support.questions import agree


def _charge_collect_and_issue(admin, pid, fee):
    priced = admin.patch(f"/api/permits/{pid}", json={"fee_amount": fee})
    assert priced.status_code == 200, priced.text
    body = {"entry_type": "payment", "description": "Check", "amount_dollars": float(fee)}
    paid = agree(admin, "POST", f"/api/permits/{pid}/fees", json=body)
    assert paid.status_code == 201, paid.text
    issued = admin.patch(f"/api/permits/{pid}", json={"status": "issued"})
    assert issued.status_code == 200, issued.text


@pytest.mark.usefixtures("sample_city")
def test_doli_quarterly_and_annual_permit_report(admin_client, applicant_client):
    yr = city_now().year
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
            "property_address": "107 Oakridge Ave",
            "description": "Re-Roof",
            "estimated_value": "7875.00",
            "contractor_name": "Ringsak Roofing",
            "contractor_license": "BC-12345",
            "accepted_terms": True,
        },
    )
    assert app.status_code == 201, app.text
    pid = app.json()["id"]

    _charge_collect_and_issue(admin_client, pid, "153.25")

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
    assert "date_finaled" in row
    assert row["paid_mark"] == "x"
    assert "total_inspector_fees" in data["totals"]

    # Quarterly CSV
    q_now = (city_now().month - 1) // 3 + 1
    csv_res = admin_client.get(f"/api/permits/reports/doli.csv?year={yr}&quarter={q_now}")
    assert csv_res.status_code == 200, csv_res.text
    assert "text/csv" in csv_res.headers.get("content-type", "")
    assert "Ringsak Roofing" in csv_res.text
    assert "Date Finaled" in csv_res.text
    assert "Totals" in csv_res.text
    assert "Total Fees (Inspector Split)" in csv_res.text

    # Printable PDF export
    pdf_res = admin_client.get(f"/api/permits/reports/doli.pdf?year={yr}&quarter={q_now}")
    assert pdf_res.status_code == 200, pdf_res.text
    assert pdf_res.content.startswith(b"%PDF-")

    # Update configurable split & columns
    cfg_res = admin_client.put(
        "/api/permits/reports/doli/config",
        json={
            "city_fee_split": 0.80,
            "plan_check_split": 0.50,
            "surcharge_rate": 0.001,
            "min_surcharge": 1.0,
            "include_contractor_license": False,
            "include_valuation": True,
            "include_city_fee_split": True,
            "include_plan_check": False,
            "include_plan_check_split": False,
            "include_surcharge": True,
            "include_paid": True,
            "include_date_finaled": True,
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
    assert "City Fee (80%)" in csv2.text
    assert "Plan Ck." not in csv2.text


@pytest.mark.usefixtures("sample_city")
def test_assessor_and_inspector_summary_reports(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Report Homeowner",
            "applicant_email": "rep@example.com",
            "property_address": "500 Lakeview Dr",
            "parcel_id": "PID-REP-500",
            "owner_name": "Report Owner",
            "estimated_value": "$45,000",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]
    pnum = sub.json()["permit_number"]

    assert admin_client.patch(f"/api/permits/{pid}", json={"status": "issued"}).status_code == 200
    assert admin_client.post(
        f"/api/permits/{pid}/inspections",
        json={"inspection_type": "Framing", "scheduled_date": day(), "inspector": "Building Inspector"},
    ).status_code == 201

    # Assessor JSON, CSV (UTF-8 BOM), and PDF matching the Assessor Permit Log format
    a_json = admin_client.get("/api/permits/reports/assessor?status=issued")
    assert a_json.status_code == 200, a_json.text
    a_data = a_json.json()
    assert a_data["total_project_value"] >= 45000.0
    a_row = next((r for r in a_data["rows"] if r["permit_number"] == pnum), None)
    assert a_row is not None
    assert a_row["parcel_id"] == "PID-REP-500"
    assert a_row["file_date"]
    assert a_row["owner_address"] == "500 Lakeview Dr"
    assert a_row["project_value"] == 45000.0

    a_all = admin_client.get("/api/permits/reports/assessor?status=all_statuses&date_field=filed")
    assert a_all.status_code == 200, a_all.text

    a_csv = admin_client.get("/api/permits/reports/assessor.csv?status=issued")
    assert a_csv.status_code == 200
    assert a_csv.content.startswith(b"\xef\xbb\xbf")
    assert b"Permit Log for" in a_csv.content
    assert b"Permit Number,File Date,Status,Closed Date,Permit Type,Permit Date,Owner Name,Owner Address,Project Value,Current Use Proposed Changes,Assessment Final Date" in a_csv.content

    a_pdf = admin_client.get("/api/permits/reports/assessor.pdf?status=issued")
    assert a_pdf.status_code == 200
    assert a_pdf.content.startswith(b"%PDF-")

    # Inspector JSON, CSV (UTF-8 BOM), and PDF
    i_json = admin_client.get("/api/permits/reports/inspector?status=inspection_requested&inspector=Building")
    assert i_json.status_code == 200, i_json.text
    assert any(r["permit_number"] == pnum and "Framing" in r["pending_inspections"] for r in i_json.json()["rows"])

    i_csv = admin_client.get("/api/permits/reports/inspector.csv?status=issued")
    assert i_csv.status_code == 200
    assert i_csv.content.startswith(b"\xef\xbb\xbf")
    assert b"Open / Pending Inspections" in i_csv.content

    i_pdf = admin_client.get("/api/permits/reports/inspector.pdf?status=issued")
    assert i_pdf.status_code == 200
    assert i_pdf.content.startswith(b"%PDF-")
