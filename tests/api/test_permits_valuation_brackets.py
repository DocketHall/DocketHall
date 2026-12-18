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

"""Tests for configurable permit valuation fee brackets."""


def test_configurable_valuation_brackets(admin_client):
    cat_res = admin_client.get("/api/permits/admin/catalog")
    assert cat_res.status_code == 200
    catalog = cat_res.json()
    settings = catalog["settings"]
    assert isinstance(settings.get("valuation_brackets"), list)
    assert len(settings["valuation_brackets"]) >= 1

    # Ensure we have a permit id to calculate against
    raw_permits = admin_client.get("/api/permits").json()
    permits = raw_permits if isinstance(raw_permits, list) else raw_permits.get("items", [])
    if not permits:
        pt_id = catalog["types"][0]["id"]
        created = admin_client.post("/api/permits", json={
            "permit_type_id": pt_id,
            "property_address": "100 Main St",
            "project_description": "Bracket test",
        })
        assert created.status_code in (200, 201), created.text
        permit_id = created.json()["id"]
    else:
        permit_id = permits[0]["id"]

    # Reject multiple open-ended brackets
    bad = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": [
            {"max_valuation": None, "base_fee": 10, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
            {"max_valuation": None, "base_fee": 20, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": False},
        ],
    })
    assert bad.status_code == 400

    # Configure MN Stat 326B.153 brackets
    mn_brackets = [
        {"max_valuation": 500, "base_fee": 29.50, "excess_over": 0, "rate_per_unit": 0, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": 2000, "base_fee": 23.50, "excess_over": 500, "rate_per_unit": 3.05, "unit_size": 100, "round_up_fraction": True},
        {"max_valuation": 25000, "base_fee": 69.25, "excess_over": 2000, "rate_per_unit": 14.00, "unit_size": 1000, "round_up_fraction": True},
        {"max_valuation": None, "base_fee": 391.25, "excess_over": 25000, "rate_per_unit": 10.10, "unit_size": 1000, "round_up_fraction": True},
    ]
    saved = admin_client.put("/api/permits/admin/settings", json={
        **settings,
        "valuation_brackets": mn_brackets,
    })
    assert saved.status_code == 200, saved.text
    assert len(saved.json()["valuation_brackets"]) == 4

    # $1,250 -> $23.50 + ceil(750/100) * $3.05 = $23.50 + 8 * $3.05 = $47.90
    calc_1 = admin_client.post(f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 1250,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_1.status_code == 200, calc_1.text
    assert calc_1.json()["base_fee_dollars"] == 47.90

    # $10,000 -> $69.25 + 8 * $14.00 = $181.25
    calc_2 = admin_client.post(f"/api/permits/{permit_id}/fees/calculate", json={
        "valuation_dollars": 10000,
        "plan_review_pct": 0,
        "add_to_ledger": False,
    })
    assert calc_2.status_code == 200, calc_2.text
    assert calc_2.json()["base_fee_dollars"] == 181.25
