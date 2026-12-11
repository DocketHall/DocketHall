"""API tests for formal permit -> contractor_licenses link & reverse lookup."""
from __future__ import annotations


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
