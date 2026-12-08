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
