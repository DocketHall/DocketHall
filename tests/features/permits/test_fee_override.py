"""Staff can override the assessed fee of a permit that already has fee entries."""
import uuid


def _priced_permit(admin) -> int:
    tag = uuid.uuid4().hex[:8]
    ptype = admin.post(
        "/api/permits/admin/types",
        json={"name": f"Priced {tag}", "pricing_mode": "fixed_instant", "base_fee_cents": 5000},
    )
    assert ptype.status_code == 201, ptype.text
    use = admin.post("/api/permits/admin/uses", json={"permit_type_id": ptype.json()["id"], "name": f"Priced use {tag}"})
    assert use.status_code == 201, use.text
    res = admin.post(
        "/api/permits",
        json={
            "permit_type_id": ptype.json()["id"], "permit_use_id": use.json()["id"], "applicant_name": "Fee Tester",
            "property_address": f"{tag} Override Way", "accepted_terms": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_fee_override_changes_the_balance_and_keeps_the_history(admin_client):
    pid = _priced_permit(admin_client)
    for new_fee, cents in (("$100.00", 10000), ("30", 3000)):
        res = admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": new_fee})
        assert res.status_code == 200, res.text
        permit = res.json()
        assert permit["fee_amount"] == f"${cents / 100:,.2f}"
        assert permit["fee_summary"]["balance_due_cents"] == cents
    entries = [(e["entry_type"], e["amount_cents"]) for e in permit["fee_entries"]]
    assert sorted(entries) == [("adjustment", -7000), ("adjustment", 5000), ("fee", 5000)]


def test_fee_override_refuses_an_amount_that_is_not_a_fee(admin_client):
    pid = _priced_permit(admin_client)
    for bad in ("", "0", "TBD"):
        assert admin_client.patch(f"/api/permits/{pid}", json={"fee_amount": bad}).status_code == 400, bad
    permit = admin_client.get(f"/api/permits/{pid}").json()
    assert permit["fee_summary"]["balance_due_cents"] == 5000


def test_fee_override_shows_in_the_fee_report(admin_client):
    pid = _priced_permit(admin_client)
    assert admin_client.patch(f"/api/permits/{pid}", json={"status": "issued", "fee_amount": "$80.00"}).status_code == 200
    number = admin_client.get(f"/api/permits/{pid}").json()["permit_number"]
    year = int(admin_client.get(f"/api/permits/{pid}").json()["issued_at"][:4])
    rows = admin_client.get(f"/api/permits/reports/doli?year={year}").json()["rows"]
    assert next(r for r in rows if r["permit_number"] == number)["city_fee"] == 80.0
