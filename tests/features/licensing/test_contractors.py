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

"""Contractors."""

from __future__ import annotations

import ast
import unittest
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from app.db import pool
from fastapi import HTTPException

from tests.support.paths import REPO

REPO_ROOT = REPO

APP_ROOT = REPO_ROOT / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

ROOT = REPO


def test_permit_contractor_id_link_and_reverse_lookup(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    # Create an active contractor registration
    c_res = admin_client.post(
        "/api/permits/contractors",
        json={
            "license_number": "MN-LINK-101",
            "business_name": "Oakwood Roofing LLC",
            "license_type": "Roofing",
            "status": "active",
            "license_expires_at": "2099-12-31",
            "insurance_expires_at": "2099-12-31",
        },
    )
    assert c_res.status_code in (200, 201), c_res.text
    cid = c_res.json()["id"]

    # 1. File a permit referencing contractor_id directly (name/license auto-populated)
    p1 = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Homeowner A",
            "property_address": "10 Oak St",
            "contractor_id": cid,
            "accepted_terms": True,
        },
    )
    assert p1.status_code in (200, 201), p1.text
    p1_data = p1.json()
    assert p1_data["contractor_id"] == cid
    assert p1_data["contractor_name"] == "Oakwood Roofing LLC"
    assert p1_data["contractor_license"] == "MN-LINK-101"

    # 2. File a permit with matching contractor_license -> auto-links contractor_id
    p2 = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Homeowner B",
            "property_address": "20 Oak St",
            "contractor_license": "mn-link-101",
            "accepted_terms": True,
        },
    )
    assert p2.status_code in (200, 201), p2.text
    assert p2.json()["contractor_id"] == cid

    # 3. Non-existent contractor_id is rejected
    bad = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Homeowner C",
            "property_address": "30 Oak St",
            "contractor_id": 999999,
            "accepted_terms": True,
        },
    )
    assert bad.status_code == 400

    # 4. Reverse lookup from contractor registration returns both linked permits
    rev = admin_client.get(f"/api/permits/contractors/{cid}/permits")
    assert rev.status_code == 200, rev.text
    linked_ids = {p["id"] for p in rev.json()}
    assert p1_data["id"] in linked_ids
    assert p2.json()["id"] in linked_ids


def test_contractor_self_service_registration_and_coi_update(admin_client, applicant_client):
    # 1. Applicant initially has no linked contractor registration
    empty = applicant_client.get("/api/permits/contractors/mine")
    assert empty.status_code == 200, empty.text
    assert empty.json()["contractor"] is None

    # 2. Applicant self-registers -> created as 'pending'
    reg = applicant_client.post(
        "/api/permits/contractors/mine",
        json={
            "license_number": "MN-SELF-777",
            "business_name": "Self-Service Electric LLC",
            "license_type": "Electrical",
            "contact_name": "Alex Spark",
            "phone": "555-0199",
            "insurance_expires_at": "2028-01-01",
        },
    )
    assert reg.status_code == 201, reg.text
    ctr = reg.json()["contractor"]
    assert ctr["status"] == "pending"
    assert ctr["license_number"] == "MN-SELF-777"

    # 3. Staff approves contractor to 'active'
    act = admin_client.patch(f"/api/permits/contractors/{ctr['id']}", json={"status": "active"})
    assert act.status_code == 200, act.text
    assert act.json()["status"] == "active"

    # 4. Contact-only update keeps status 'active'
    c_upd = applicant_client.patch("/api/permits/contractors/mine", json={"phone": "555-0200"})
    assert c_upd.status_code == 200, c_upd.text
    assert c_upd.json()["contractor"]["phone"] == "555-0200"
    assert c_upd.json()["contractor"]["status"] == "active"

    # 5. Compliance-field update moves status back to 'pending' for review
    comp_upd = applicant_client.patch(
        "/api/permits/contractors/mine",
        json={"insurance_expires_at": "2029-01-01"},
    )
    assert comp_upd.status_code == 200, comp_upd.text
    assert comp_upd.json()["contractor"]["status"] == "pending"

    # 6. Upload COI via self-service endpoint
    coi = applicant_client.post(
        "/api/permits/contractors/mine/coi",
        files={"file": ("coi-2029.pdf", b"%PDF-1.4 mock coi", "application/pdf")},
    )
    assert coi.status_code == 201, coi.text
    assert coi.json()["contractor"]["coi_on_file"] is True
    assert coi.json()["contractor"]["status"] == "pending"


def test_bulk_csv_importers_parcels_contractors_and_permits(admin_client):
    """Bulk CSV importers for parcels, contractors, and historical permits work with templates."""
    # 1. Parcels template + import
    tpl_p = admin_client.get("/api/permits/parcels/import-template.csv")
    assert tpl_p.status_code == 200
    pid = f"PAR-{uuid.uuid4().hex[:6].upper()}"
    csv_p = f"parcel_id,address,owner_name\n{pid},500 Import Rd,Jane Owner\n".encode()
    imp_p = admin_client.post("/api/permits/parcels/import-csv", files={"file": ("parcels.csv", csv_p, "text/csv")})
    assert imp_p.status_code == 200
    assert imp_p.json()["imported"] == 1

    # 2. Contractors template + import
    tpl_c = admin_client.get("/api/permits/contractors/import-template.csv")
    assert tpl_c.status_code == 200
    lic = f"LIC-{uuid.uuid4().hex[:6].upper()}"
    csv_c = f"license_number,business_name,license_type,status\n{lic},CSV Builders LLC,Electrical,active\n".encode()
    imp_c = admin_client.post("/api/permits/contractors/import-csv", files={"file": ("contractors.csv", csv_c, "text/csv")})
    assert imp_c.status_code == 200
    assert imp_c.json()["imported"] == 1

    # 3. Historical permits template + import
    tpl_h = admin_client.get("/api/permits/import-template.csv")
    assert tpl_h.status_code == 200
    pnum = f"PRM-HIST-{uuid.uuid4().hex[:6].upper()}"
    csv_h = (
        "permit_number,permit_type_name,applicant_name,property_address,fee_amount,payment_status,status\n"
        f"{pnum},Building Permit,Old Owner,100 Legacy Way,$100.00,paid,closed\n"
    ).encode()
    imp_h = admin_client.post("/api/permits/import-csv", files={"file": ("permits.csv", csv_h, "text/csv")})
    assert imp_h.status_code == 200
    assert imp_h.json()["imported"] == 1


def test_contractor_auto_link_requires_verified_email(admin_client, anon_client):
    suffix = uuid.uuid4().hex[:8]
    email = f"contractor-{suffix}@example.com"
    created = admin_client.post(
        "/api/permits/contractors",
        json={
            "business_name": f"Acme Builders {suffix}",
            "license_number": f"LIC-{suffix}",
            "trade_type": "general",
            "email": email,
        },
    )
    assert created.status_code == 201, created.text

    # Create a new resident user with the same email, keeping email_verified = FALSE
    uname = f"unver_{suffix}"
    reg = admin_client.post(
        "/api/users",
        json={
            "username": uname,
            "email": email,
            "role": "applicant",
            "full_name": "Unverified User",
        },
    )
    assert reg.status_code == 201, reg.text
    pw = reg.json()["generated_password"]
    with pool.connection() as conn:
        conn.execute("UPDATE users SET email_verified = FALSE WHERE username = %s", (uname,))

    login = anon_client.post("/api/login", json={"username": uname, "password": pw})
    assert login.status_code == 200, login.text

    mine = anon_client.get("/api/permits/contractors/mine")
    assert mine.status_code == 200
    assert mine.json()["contractor"] is None


class ContractorsTests(unittest.TestCase):
    def test_contractor_self_endpoints_block_revoked_suspended_and_demo(self):
        src, tree = _parse_file("permits/imports_and_contractors.py")
        patch_src = ast.get_source_segment(src, _find_func(tree, "update_my_contractor_profile")) or ""
        self.assertIn('if cur_status in ("revoked", "suspended"):', patch_src)
        self.assertIn("status_code=403", patch_src)

        coi_src = ast.get_source_segment(src, _find_func(tree, "upload_my_contractor_coi")) or ""
        self.assertIn('require_not_demo_mode("Uploading contractor COI")', coi_src)
        self.assertIn('if cur_status in ("revoked", "suspended"):', coi_src)
        self.assertIn("status_code=403", coi_src)

    def test_contractor_models_reject_invalid_email(self):
        from app.permits.models import (
            ContractorIn,
            ContractorPatch,
            ContractorSelfPatchIn,
            ContractorSelfRegisterIn,
        )
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            ContractorIn(license_number="LIC-1", business_name="Acme", email="bad\r\n@example.com")
        with self.assertRaises(ValidationError):
            ContractorSelfRegisterIn(license_number="LIC-1", business_name="Acme", email="not-an-email")
        with self.assertRaises(ValidationError):
            ContractorSelfPatchIn(email="bad@")
        with self.assertRaises(ValidationError):
            ContractorPatch(email="bad@example..com")

    def test_check_contractor_compliance_strips_pii_when_include_private_false(self):
        from app.permits.helpers import _check_contractor_compliance

        future = date.today() + timedelta(days=90)
        sample_row = (
            7, "LIC-100", "Acme Builders", "General", "Jane Doe", "jane@acme.test",
            "555-0100", "123 Main St", future, "Acme Ins", "POL-999", future,
            "$50,000", future, "active", "Internal staff note", None, None,
            "coi.pdf", "application/pdf", 1234, "coi/key.pdf",
        )

        class _FakeCursor:
            def __init__(self, row):
                self._row = row

            def fetchone(self):
                return self._row

        class _FakeConn:
            def execute(self, *_args, **_kwargs):
                return _FakeCursor(sample_row)

        res = _check_contractor_compliance(_FakeConn(), contractor_id=7, include_private=False)
        self.assertTrue(res["matched"])
        c = res["contractor"]
        self.assertEqual(c["business_name"], "Acme Builders")
        self.assertTrue(c["coi_on_file"])
        for private_key in (
            "contact_name", "email", "phone", "address",
            "insurance_carrier", "insurance_policy_no", "bond_amount",
            "notes", "documents",
        ):
            self.assertNotIn(private_key, c)

    def test_contractor_self_patch_demo_mode_email_throttle_and_coi_delete_sync(self):
        from app.permits.imports_and_contractors import update_my_contractor_profile
        from app.permits.models import ContractorSelfPatchIn

        with patch("app.permits.imports_and_contractors.require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="demo")):
            with self.assertRaises(HTTPException) as ctx:
                update_my_contractor_profile(ContractorSelfPatchIn(), MagicMock(), {"id": 1, "username": "c1", "role": "applicant"})
            self.assertEqual(ctx.exception.status_code, 403)

        imp_src = (ROOT / "api" / "app" / "permits" / "imports_and_contractors.py").read_text(encoding="utf-8")
        self.assertIn("DELETE FROM contractor_documents WHERE contractor_id = %s AND object_key = %s", imp_src)
        self.assertIn("except UniqueViolation as exc:", imp_src)
