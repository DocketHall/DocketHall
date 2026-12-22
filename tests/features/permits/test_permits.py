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

"""Permits."""

from __future__ import annotations

import asyncio
import os
import sys
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from app.civic_time import city_now
from fastapi import HTTPException
from pydantic import ValidationError

from tests.support.paths import REPO

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"

class _FakeConnBase:
    """Minimal context-manager connection stub supporting conn.transaction()."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def transaction(self):
        return self

ROOT = REPO


def test_missing_s3_permit_document_returns_404_not_500(admin_client):
    cat = admin_client.get("/api/permits/public/catalog").json()
    types = cat.get("types") or []
    uses = cat.get("uses") or []
    if not types or not uses:
        return
    ptype_id = types[0]["id"]
    matching_uses = [u for u in uses if u.get("permit_type_id") in (None, ptype_id)] or uses
    p_res = admin_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": matching_uses[0]["id"],
            "applicant_name": "Missing File",
            "applicant_email": "mf@example.com",
            "property_address": "100 Main St",
            "description": "Missing file 404 test",
            "accepted_terms": True,
        },
    )
    assert p_res.status_code == 201
    pid = p_res.json()["id"]
    from app.db import pool
    with pool.connection() as conn:
        did = conn.execute(
            "INSERT INTO permit_documents (permit_id, filename, object_key) VALUES (%s, 'missing.pdf', 'permits/missing/nope.pdf') RETURNING id",
            (pid,),
        ).fetchone()[0]
    try:
        dl = admin_client.get(f"/api/permits/{pid}/documents/{did}/download")
        assert dl.status_code == 404
    finally:
        admin_client.delete(f"/api/permits/{pid}")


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


def test_build_external_payment_url_cpteller_prefill():
    import urllib.parse

    from app.permits import build_external_payment_url

    base = "https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP"
    url = build_external_payment_url(
        base,
        {
            "permit_number": "PRM-2026-0042",
            "fee_amount": "$120.00",
            "applicant_name": "Jane Resident",
            "property_address": "101 Oakridge Ln",
            "applicant_email": "jane@example.com",
            "applicant_phone": "651-555-0100",
        },
    )
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert qs["op"] == ["DEMO_PORTAL_OP"]
    assert qs["Account"] == ["~PRM-2026-0042"]
    assert qs["Comments"] == ["PRM-2026-0042"]
    assert qs["Amount"] == ["120.00"]
    assert qs["FirstName"] == ["Jane"]
    assert qs["LastName"] == ["Resident"]
    assert qs["Address1"] == ["101 Oakridge Ln"]
    assert qs["Email"] == ["jane@example.com"]
    assert qs["Phone"] == ["651-555-0100"]

    # Complex fee string should omit Amount rather than guessing
    url2 = build_external_payment_url(
        base,
        {"permit_number": "PRM-2026-0043", "fee_amount": "$120 + $3,500 refundable escrow"},
    )
    qs2 = urllib.parse.parse_qs(urllib.parse.urlsplit(url2).query)
    assert qs2["Account"] == ["~PRM-2026-0043"]
    assert "Amount" not in qs2

    # Non-CP-Teller URLs are returned unchanged
    other = "https://payments.example.org/pay"
    assert build_external_payment_url(other, {"permit_number": "PRM-2026-0044"}) == other


def test_permit_payment_request_sent_only_when_fee_known(admin_client, monkeypatch):
    """Submitting with no fee omits payment request; setting fee later sends payment request."""
    sent = []

    def _capture_email(to_emails, subject, body, **kwargs):
        sent.append({"to": to_emails, "subject": subject, "body": body})

    monkeypatch.setattr("app.permits.routes.send_direct_email", _capture_email)
    monkeypatch.setattr("app.permits.helpers.send_direct_email", _capture_email)

    # Configure external payment_url so we can verify link suppression/inclusion
    cat_res = admin_client.get("/api/permits/admin/catalog")
    assert cat_res.status_code == 200
    orig_settings = cat_res.json()["settings"]
    admin_client.put(
        "/api/permits/admin/settings",
        json={
            **orig_settings,
            "payment_url": "https://secure.cpteller.com/terminal/portal/?op=TEST123",
            "payment_instructions": "Pay online or at City Hall.",
        },
    )

    try:
        t_res = admin_client.post(
            "/api/permits/admin/types",
            json={"name": "Delayed Fee Type", "kind": "construction", "sort_order": 98},
        )
        assert t_res.status_code == 201
        ptype_id = t_res.json()["id"]

        u_res = admin_client.post(
            "/api/permits/admin/uses",
            json={"permit_type_id": ptype_id, "name": "Variable Scope", "fee_amount": "", "sort_order": 1},
        )
        assert u_res.status_code == 201
        puse_id = u_res.json()["id"]

        # 1. Submit with no fee -> confirmation email must NOT include payment link
        sub = admin_client.post(
            "/api/permits",
            json={
                "permit_type_id": ptype_id,
                "permit_use_id": puse_id,
                "applicant_name": "Alex Applicant",
                "applicant_email": "alex@example.com",
                "property_address": "202 Oak St",
                "accepted_terms": True,
            },
        )
        assert sub.status_code == 201, sub.text
        pid = sub.json()["id"]
        assert len(sent) == 1
        assert "Permit Application Received" in sent[0]["subject"]
        assert "Pay online:" not in sent[0]["body"]
        assert "Fee Amount:" not in sent[0]["body"]

        # 2. Staff sets fee_amount later while unpaid -> payment request email IS sent
        sent.clear()
        upd = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": "$175.00"})
        assert upd.status_code == 200, upd.text
        assert len(sent) == 1
        assert sent[0]["to"] == ["alex@example.com"]
        assert "Payment Request for Permit" in sent[0]["subject"]
        assert "$175.00" in sent[0]["body"]
        assert "Amount=175.00" in sent[0]["body"]

        # 3. Staff adds a fee ledger entry -> payment request email IS sent with updated balance
        sent.clear()
        fee_res = admin_client.post(
            f"/api/permits/{pid}/fees",
            json={"entry_type": "fee", "description": "Plan Review", "amount_dollars": 25.0},
        )
        assert fee_res.status_code == 201, fee_res.text
        assert len(sent) == 1
        assert "Payment Request for Permit" in sent[0]["subject"]
        assert "$25.00" in sent[0]["body"]

        # 4. Staff marks paid while updating fee -> NO payment request sent
        sent.clear()
        paid_upd = admin_client.patch(
            f"/api/permits/{pid}",
            json={"fee_amount": "$200.00", "payment_status": "paid"},
        )
        assert paid_upd.status_code == 200, paid_upd.text
        assert len(sent) == 0
    finally:
        admin_client.put("/api/permits/admin/settings", json=orig_settings)


def test_permit_configurable_workflow_and_revision_loop(admin_client, applicant_client):
    """Permit types support configurable workflows with automatic handoffs and applicant revision loops."""
    t_res = admin_client.post(
        "/api/permits/admin/types",
        json={
            "name": "Custom Site Plan",
            "kind": "construction",
            "sort_order": 99,
            "workflow_template": [
                {"step_name": "Zoning Tech Check", "department": "Zoning", "assigned_to": "zoning_tech"},
                {"step_name": "Planner / Engineer", "department": "Planning", "assigned_to": "city_engineer"},
                {"step_name": "Final Approval", "department": "Permits", "assigned_to": "permit_clerk"},
            ],
        },
    )
    assert t_res.status_code == 201, t_res.text
    ptype_id = t_res.json()["id"]
    assert len(t_res.json()["workflow_template"]) == 3

    u_res = admin_client.post(
        "/api/permits/admin/uses",
        json={"permit_type_id": ptype_id, "name": "Commercial Addition", "fee_amount": "$100", "sort_order": 1},
    )
    assert u_res.status_code == 201
    puse_id = u_res.json()["id"]

    # Applicant submits permit -> seeded with 3 steps, step 1 in_progress & assigned_to=zoning_tech
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Pat Applicant",
            "applicant_email": "pat@example.com",
            "property_address": "500 Main St",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    permit = sub.json()
    pid = permit["id"]
    steps = permit["workflow_steps"]
    assert [s["step_name"] for s in steps] == ["Zoning Tech Check", "Planner / Engineer", "Final Approval"]
    assert [s["status"] for s in steps] == ["in_progress", "pending", "pending"]
    assert permit["assigned_to"] == ""  # staff assignments are not shown to the applicant
    assert admin_client.get(f"/api/permits/{pid}").json()["assigned_to"] == "zoning_tech"

    # Approving step 1 automatically advances step 2 -> in_progress, assigned_to -> city_engineer, permit -> under_review
    s1 = admin_client.patch(f"/api/permits/{pid}/workflow/{steps[0]['id']}", json={"status": "approved"})
    assert s1.status_code == 200, s1.text
    p1 = s1.json()
    assert p1["status"] == "under_review"
    assert p1["assigned_to"] == "city_engineer"
    assert [s["status"] for s in p1["workflow_steps"]] == ["approved", "in_progress", "pending"]

    # Step 2 requests revisions -> permit automatically moves to needs_info
    s2 = admin_client.patch(f"/api/permits/{pid}/workflow/{steps[1]['id']}", json={"status": "revisions_required", "notes": "Add drainage calcs"})
    assert s2.status_code == 200, s2.text
    p2 = s2.json()
    assert p2["status"] == "needs_info"
    assert p2["workflow_steps"][1]["status"] == "revisions_required"

    # Applicant replies -> permit automatically moves back to under_review and step 2 resumes in_progress
    msg = applicant_client.post(f"/api/permits/{pid}/messages", json={"body": "Uploaded drainage calcs."})
    assert msg.status_code == 201, msg.text
    p3 = msg.json()
    assert p3["status"] == "under_review"
    assert p3["workflow_steps"][1]["status"] == "in_progress"


def test_user_title_and_send_permit_for_review(admin_client, applicant_client, monkeypatch):
    """Creating a staff user with a title and sending a permit for review logs message, workflow step, and emails link."""
    sent_emails = []
    monkeypatch.setattr(
        "app.permits.workflow_and_inspections.send_direct_email",
        lambda to, subject, body, link_path="", request=None: sent_emails.append(
            {"to": to, "subject": subject, "body": body, "link_path": link_path}
        ),
    )

    u_res = admin_client.post(
        "/api/users",
        json={
            "username": "eng_rev_test",
            "role": "non_admin_staff",
            "email": "eng_rev_test@city.gov",
            "title": "City Engineer",
        },
    )
    assert u_res.status_code == 201, u_res.text
    eng_user = u_res.json()
    assert eng_user["title"] == "City Engineer"

    u_res2 = admin_client.post(
        "/api/users",
        json={
            "username": "plan_rev_test",
            "role": "non_admin_staff",
            "email": "plan_rev_test@city.gov",
            "title": "City Planner",
        },
    )
    assert u_res2.status_code == 201, u_res2.text
    plan_user = u_res2.json()

    staff_res = admin_client.get("/api/permits/staff-users")
    assert staff_res.status_code == 200, staff_res.text
    eng_entry = next(u for u in staff_res.json() if u["username"] == "eng_rev_test")
    assert eng_entry["title"] == "City Engineer"
    assert eng_entry["can_manage_permits"] is False

    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Sam Builder",
            "applicant_email": "sam@example.com",
            "property_address": "123 Oak Ave",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]

    send_res = admin_client.post(
        f"/api/permits/{pid}/send-for-review",
        json={"user_ids": [eng_user["id"], plan_user["id"]], "message": "Please check driveway setback."},
    )
    assert send_res.status_code == 200, send_res.text
    updated = send_res.json()
    assert updated["status"] == "under_review"
    assert updated["assigned_to"] == "eng_rev_test, plan_rev_test"
    assert any(
        w["status"] == "in_progress" and w["department"] == "City Engineer" and w["assigned_to"] == "eng_rev_test"
        for w in updated["workflow_steps"]
    )
    assert any(
        w["status"] == "in_progress" and w["department"] == "City Planner" and w["assigned_to"] == "plan_rev_test"
        for w in updated["workflow_steps"]
    )
    assert any(
        m["is_internal"] and "City Engineer (eng_rev_test), City Planner (plan_rev_test)" in m["body"] and "Please check driveway setback." in m["body"]
        for m in updated["messages"]
    )
    assert any(
        e["to"] == ["eng_rev_test@city.gov"] and f"/app#permits-review/{pid}" in e["link_path"] and "Please check driveway setback." in e["body"]
        for e in sent_emails
    )
    assert any(
        e["to"] == ["plan_rev_test@city.gov"] and f"/app#permits-review/{pid}" in e["link_path"] and "Please check driveway setback." in e["body"]
        for e in sent_emails
    )


def test_issuance_blocked_by_unmet_prerequisite_unless_overridden(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    prereq = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Prereq Owner",
            "property_address": "10 Main St",
            "accepted_terms": True,
        },
    )
    assert prereq.status_code == 201
    prereq_id = prereq.json()["id"]

    child = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Prereq Owner",
            "property_address": "10 Main St",
            "prerequisite_permit_id": prereq_id,
            "accepted_terms": True,
        },
    )
    assert child.status_code == 201
    child_id = child.json()["id"]

    blocked = admin_client.patch(f"/api/permits/{child_id}", json={"status": "issued"})
    assert blocked.status_code == 400
    assert "Prerequisite" in blocked.json()["detail"]

    overridden = admin_client.patch(
        f"/api/permits/{child_id}",
        json={"status": "issued", "override_gates": True},
    )
    assert overridden.status_code == 200
    assert overridden.json()["status"] == "issued"


def test_contractor_registration_coi_upload_link_and_download(admin_client, applicant_client):
    c_res = admin_client.post(
        "/api/permits/contractors",
        json={
            "license_number": "MN-COI-999",
            "business_name": "North Shore Builders",
            "license_type": "General Contractor",
            "status": "active",
        },
    )
    assert c_res.status_code == 201, c_res.text
    cid = c_res.json()["id"]
    assert c_res.json()["coi_on_file"] is False

    up = admin_client.post(
        f"/api/permits/contractors/{cid}/documents",
        files={"file": ("north_shore_coi_v1.pdf", b"%PDF-1.4\nCOI1", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    assert up.json()["coi_on_file"] is True
    assert up.json()["coi_filename"] == "north_shore_coi_v1.pdf"
    doc1_id = up.json()["documents"][0]["id"]

    # Uploading a replacement COI supersedes v1 while preserving version history
    up2 = admin_client.post(
        f"/api/permits/contractors/{cid}/documents",
        files={"file": ("north_shore_coi_v2.pdf", b"%PDF-1.4\nCOI2", "application/pdf")},
        data={"supersede_existing": "true"},
    )
    assert up2.status_code == 201, up2.text
    docs2 = up2.json()["documents"]
    assert len(docs2) == 2
    assert docs2[0]["is_superseded"] is True
    assert docs2[1]["is_superseded"] is False
    assert up2.json()["coi_filename"] == "north_shore_coi_v2.pdf"
    doc2_id = docs2[1]["id"]

    reg = applicant_client.get("/api/permits/contractors/registered?q=MN-COI-999")
    assert reg.status_code == 200, reg.text
    assert any(r["license_number"] == "MN-COI-999" and r["coi_on_file"] is True for r in reg.json())

    chk = applicant_client.get("/api/permits/contractors/check?license=MN-COI-999")
    assert chk.status_code == 200, chk.text
    assert chk.json()["matched"] is True
    assert chk.json()["contractor"]["coi_on_file"] is True

    dl = admin_client.get(f"/api/permits/contractors/{cid}/documents/{doc2_id}/download")
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-1.4")

    # Toggle supersede on v2 -> no active COI left
    sup = admin_client.patch(f"/api/permits/contractors/{cid}/documents/{doc2_id}/supersede")
    assert sup.status_code == 200
    assert sup.json()["coi_on_file"] is False

    # Restore v1
    rest = admin_client.patch(f"/api/permits/contractors/{cid}/documents/{doc1_id}/supersede")
    assert rest.status_code == 200
    assert rest.json()["coi_on_file"] is True
    assert rest.json()["coi_filename"] == "north_shore_coi_v1.pdf"

    rm = admin_client.delete(f"/api/permits/contractors/{cid}/documents/{doc1_id}")
    assert rm.status_code == 200
    assert rm.json()["coi_on_file"] is False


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

    # 3. Clerk adds a consultant fee -> balance due becomes $50.00; closing without override is blocked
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
    assert blocked_close.status_code == 400
    assert "Balance due" in blocked_close.json()["detail"]

    # Adjust consultant fee amount via PATCH, then close with override_unpaid_balance=True
    adj = admin_client.patch(
        f"/api/permits/{pid}/fees/{cons_id}",
        json={"amount_dollars": 75.00, "description": "Revised Engineering Review"},
    )
    assert adj.status_code == 200, adj.text
    assert adj.json()["fee_summary"]["balance_due_cents"] == 7500

    ok_close = admin_client.patch(
        f"/api/permits/{pid}",
        json={"status": "closed", "override_unpaid_balance": True},
    )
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
        files={"file": ("as_built.pdf", b"%PDF-1.4\nasbuilt", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    assert up.json()["as_built_status"] == "under_review"

    # Gavel surfaces As-Built Review
    gavel = admin_client.get("/api/notifications/pending").json()["items"]
    assert any(it["key"] == f"permit-as-built-{pid}" for it in gavel)

    # Request revisions -> revision_requested
    rev = admin_client.post(
        f"/api/permits/{pid}/as-built/review",
        json={"action": "request_revisions", "notes": "Missing culvert invert elevation"},
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["as_built_status"] == "revision_requested"

    # Approve As-Built -> approved; closing now succeeds
    app = admin_client.post(
        f"/api/permits/{pid}/as-built/review",
        json={"action": "approve", "notes": "Verified elevations"},
    )
    assert app.status_code == 200, app.text
    assert app.json()["as_built_status"] == "approved"
    assert app.json()["as_built_approved_by"] != ""

    closed = admin_client.patch(f"/api/permits/{pid}", json={"status": "closed"})
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"


def test_property_survey_history_log_and_lookup(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    # Create a parcel and submit a permit at that address
    parcel_res = admin_client.post(
        "/api/permits/parcels",
        json={"parcel_id": "PID-SURV-101", "address": "101 Survey Ln", "owner_name": "Survey Owner"},
    )
    assert parcel_res.status_code == 201, parcel_res.text
    parcel_db_id = parcel_res.json()["id"]

    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Survey Owner",
            "applicant_email": "surv@example.com",
            "property_address": "101 Survey Ln",
            "parcel_id": "PID-SURV-101",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]

    # Unverified applicant upload on a 'submitted' permit must NOT pollute property_surveys
    unverified_up = applicant_client.post(
        f"/api/permits/{pid}/documents",
        data={"doc_category": "Land Survey / Photos", "title": "Unverified Draft Survey"},
        files={"file": ("unverified.pdf", b"%PDF-1.4\nunverified", "application/pdf")},
    )
    assert unverified_up.status_code == 201, unverified_up.text
    prof_before = admin_client.get("/api/permits/parcels/profile?parcel_id=PID-SURV-101")
    assert prof_before.status_code == 200, prof_before.text
    assert len(prof_before.json()["surveys"]) == 0

    # Approve the permit; subsequent survey upload is promoted into property_surveys
    appr = admin_client.patch(f"/api/permits/{pid}", json={"status": "approved"})
    assert appr.status_code == 200, appr.text

    # Upload a Survey document on approved Permit #1 -> auto-indexed into property_surveys
    up = applicant_client.post(
        f"/api/permits/{pid}/documents",
        data={"doc_category": "Land Survey / Photos", "title": "2026 Boundary Survey"},
        files={"file": ("survey.pdf", b"%PDF-1.4\nsurvey", "application/pdf")},
    )
    assert up.status_code == 201, up.text

    # Property profile lists the survey, and lookup endpoint finds it for Permit #2
    prof = admin_client.get("/api/permits/parcels/profile?parcel_id=PID-SURV-101")
    assert prof.status_code == 200, prof.text
    surveys = prof.json()["surveys"]
    assert len(surveys) == 1
    assert surveys[0]["survey_type"] == "boundary"

    # Download survey PDF
    dl = applicant_client.get(f"/api/permits/surveys/{surveys[0]['id']}/download")
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-1.4")

    # Lookup by address returns latest survey
    lk = applicant_client.get("/api/permits/surveys/lookup?address=101+Survey+Ln")
    assert lk.status_code == 200, lk.text
    assert lk.json()["count"] == 1
    assert lk.json()["latest"]["survey_type"] == "boundary"

    # Upload a historical survey directly to the parcel
    hist = admin_client.post(
        f"/api/permits/parcels/{parcel_db_id}/surveys",
        data={"survey_type": "topographic", "survey_date": "2019-06-15", "surveyor_name": "Legacy Surveyors", "notes": "19-lot topo"},
        files={"file": ("topo_2019.pdf", b"%PDF-1.4\ntopo", "application/pdf")},
    )
    assert hist.status_code == 201, hist.text
    assert hist.json()["survey_type"] == "topographic"
    assert hist.json()["surveyor_name"] == "Legacy Surveyors"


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
        json={"inspection_type": "Framing", "scheduled_date": "2026-12-20", "inspector": "Building Inspector"},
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


class PermitsTests(unittest.TestCase):
    def test_applicant_blocked_on_terminal_permits_and_approved_as_built_not_reset(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.permits import documents as pdocs
        from fastapi import HTTPException

        applicant = {"id": 7, "username": "alice", "role": "applicant", "permissions": ["permits.submit"]}
        base_permit = {
            "id": 10,
            "permit_number": "PRM-2026-0010",
            "applicant_user_id": 7,
            "property_address": "100 Main St",
            "parcel_id": "P-1",
            "owner_name": "Alice",
            "status": "denied",
            "requires_as_built": True,
            "as_built_status": "approved",
            "as_built_approver_role": "city_engineer",
        }

        class _NoOpConn(_FakeConnBase):
            def __init__(self):
                self.queries: list[str] = []

            def execute(self, q, params=()):
                self.queries.append(str(q))
                res = MagicMock()
                res.fetchone.return_value = None
                res.fetchall.return_value = []
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _NoOpConn()

        for terminal_status in ("denied", "withdrawn", "expired", "closed"):
            p = dict(base_permit, status=terminal_status)
            fake_file = MagicMock()
            fake_file.filename = "plan.pdf"
            fake_file.read = AsyncMock(return_value=b"%PDF-1.4 test")
            with (
                patch.object(pdocs, "require_not_demo_mode"),
                patch.object(pdocs, "pool", fake_pool),
                patch.object(pdocs, "_get_permit_or_404", return_value=p),
            ):
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(
                        pdocs.upload_permit_document(
                            permit_id=10,
                            request=MagicMock(),
                            file=fake_file,
                            doc_category="Plans",
                            title="Plan",
                            inspection_id=None,
                            revision_round=1,
                            user=applicant,
                        )
                    )
                self.assertEqual(ctx.exception.status_code, 400, f"Status {terminal_status!r} must be rejected")

        # Uploading an As-Built doc on an issued permit with as_built_status='approved' must NOT reset status
        approved_permit = dict(base_permit, status="issued", as_built_status="approved")
        conn_approved = _NoOpConn()
        fake_pool.connection.return_value = conn_approved
        fake_file = MagicMock()
        fake_file.filename = "asbuilt.pdf"
        fake_file.read = AsyncMock(return_value=b"%PDF-1.4 asbuilt")
        email_mock = MagicMock()

        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "_get_permit_or_404", return_value=approved_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "_storage", return_value=MagicMock()),
            patch.object(pdocs, "_bucket", return_value="b"),
            patch.object(pdocs, "_find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "_notify_permit_staff"),
            patch.object(pdocs, "send_direct_email", email_mock),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertFalse(any("as_built_status = 'under_review'" in q for q in conn_approved.queries))
        email_mock.assert_not_called()

        # Uploading an As-Built doc when as_built_status='pending_submission' DOES transition to under_review
        pending_permit = dict(base_permit, status="issued", as_built_status="pending_submission")
        conn_pending = _NoOpConn()
        fake_pool.connection.return_value = conn_pending
        fake_file2 = MagicMock()
        fake_file2.filename = "asbuilt2.pdf"
        fake_file2.read = AsyncMock(return_value=b"%PDF-1.4 asbuilt2")
        with (
            patch.object(pdocs, "require_not_demo_mode"),
            patch.object(pdocs, "pool", fake_pool),
            patch.object(pdocs, "_get_permit_or_404", return_value=pending_permit),
            patch.object(pdocs, "validate_document_upload", return_value="application/pdf"),
            patch.object(pdocs, "_storage", return_value=MagicMock()),
            patch.object(pdocs, "_bucket", return_value="b"),
            patch.object(pdocs, "_find_or_create_parcel_for_permit", return_value=None),
            patch.object(pdocs, "_notify_permit_staff"),
            patch.object(pdocs, "send_direct_email"),
        ):
            asyncio.run(
                pdocs.upload_permit_document(
                    permit_id=10,
                    request=MagicMock(),
                    file=fake_file2,
                    doc_category="As-Built",
                    title="As-Built",
                    inspection_id=None,
                    revision_round=1,
                    user=applicant,
                )
            )
        self.assertTrue(any("as_built_status = 'under_review'" in q for q in conn_pending.queries))

    def test_permit_and_compliance_models_validate_emails(self):
        from app.permits.models import (
            ComplianceProgramIn,
            ComplianceProgramPatch,
            PermitCreateIn,
            PermitDraftPatchIn,
            PermitPatchIn,
        )

        with self.assertRaises(ValueError):
            PermitCreateIn(permit_type_id=1, permit_use_id=1, applicant_email="not-an-email")
        with self.assertRaises(ValueError):
            PermitDraftPatchIn(applicant_email="bad\x00@example.com")
        with self.assertRaises(ValueError):
            PermitPatchIn(applicant_email="bad@@example.com")
        with self.assertRaises(ValueError):
            ComplianceProgramIn(property_address="100 Main St", local_agent_email="invalid")
        with self.assertRaises(ValueError):
            ComplianceProgramPatch(local_agent_email="invalid")

    def test_permit_rate_limit_rules_and_caps(self):
        from app import rate_limit

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits"), ("/api/permits", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/submit"), ("/api/permits/submit", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/42/documents"), ("/api/permits/documents", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("GET", "/api/permits/public/catalog"), ("/api/permits/public/catalog", 60, 60))

        routes_src = (ROOT / "api" / "app" / "permits" / "routes.py").read_text(encoding="utf-8")
        docs_src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_DRAFTS_PER_USER", routes_src)
        self.assertIn("_MAX_ACTIVE_PERMITS_PER_USER", routes_src)
        self.assertIn("MAX_DOCS_PER_PERMIT", docs_src)

    def test_update_portal_settings_blocked_in_demo_mode_and_catalog_cached(self):
        from app.permits.routes import PortalSettingsIn, update_portal_settings

        with patch("app.permits.routes.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as ctx:
                update_portal_settings(PortalSettingsIn(), {"username": "admin", "role": "admin"})
            self.assertEqual(ctx.exception.status_code, 403)

        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn('"/api/permits/public/catalog"', main_src)

    def test_permit_pdf_qr_resolves_tenant_base_url_and_as_built_status_matches(self):
        from app.tenancy import resolve_tenant_base_url, tenant_context

        env = {
            "APP_BASE_URL": "https://portal.example.com",
            "MULTI_TENANT": "true",
            "TENANT_BASE_DOMAIN": "example.com",
        }
        with patch.dict(os.environ, env, clear=False):
            with tenant_context("oak_ridge", "tenant_oak_ridge"):
                mock_conn = MagicMock()
                mock_conn.__enter__.return_value = mock_conn
                mock_conn.execute.return_value.fetchone.return_value = ("oakridge.gov",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oakridge.gov")

                mock_conn.execute.return_value.fetchone.return_value = ("",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oak-ridge.example.com")

        docs_src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn("resolve_tenant_base_url()", docs_src)
        self.assertIn('("pending_submission", "revision_requested")', docs_src)
        self.assertNotIn("revisions_required", docs_src)

    def test_permit_self_service_rate_limits_and_message_body_cap(self):
        from app import rate_limit
        from app.permits.models import PermitMessageIn

        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/inspections"), ("/api/permits/inspections", 15, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/messages"), ("/api/permits/messages", 20, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/12/renew"), ("/api/permits/renew", 10, 60))
        self.assertEqual(rate_limit.match_rate_limit_rule("POST", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine", 10, 300))
        self.assertEqual(rate_limit.match_rate_limit_rule("PATCH", "/api/permits/contractors/mine"), ("/api/permits/contractors/mine", 10, 300))

        with self.assertRaises(ValidationError):
            PermitMessageIn(body="x" * 20001)
