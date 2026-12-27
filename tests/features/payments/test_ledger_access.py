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

"""Ledger access."""

from __future__ import annotations

import uuid

import pytest
from tests.support.questions import agree


def _bill(client, bill_type, ref):
    r = client.post("/api/payments/bills", json={"bill_type": bill_type, "reference_number": ref, "amount_due": "$25.00", "payer_name": "Pat", "description": "Fee"})
    assert r.status_code in (200, 201), r.text
    return r.json()

@pytest.fixture()
def licensing_clerk(api_app, admin_client):
    """Staff member whose only grant is licensing.manage."""
    from app.db import pool
    from fastapi.testclient import TestClient

    name = f"lic_{uuid.uuid4().hex[:8]}"
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    res = client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"})
    assert res.status_code == 201, res.text
    with pool.connection() as conn:
        conn.execute(
            "UPDATE users SET role = 'non_admin_staff', permissions = '[\"licensing.manage\"]'::jsonb WHERE username = %s", (name,)
        )
    return client


def test_one_ledger_can_list_several_bill_types(admin_client):
    for bill_type in ("utility", "license", "misc"):
        _bill(admin_client, bill_type, f"LEDGER-{bill_type}")
    r = admin_client.get("/api/payments/bills", params={"bill_type": "license,misc", "limit": 200})
    assert r.status_code == 200, r.text
    found = {b["bill_type"] for b in r.json()}
    assert found == {"license", "misc"}

    rec = admin_client.get("/api/payments/reconciliation", params={"bill_type": "license,misc"})
    assert rec.status_code == 200, rec.text


def test_ledger_list_still_checks_permission_for_every_type():
    from app.payments.bills import parse_bill_types, require_bill_type_permission
    from fastapi import HTTPException

    clerk = {"username": "ledger_clerk", "role": "non_admin_staff", "permissions": ["utilities.manage"]}
    assert sorted(parse_bill_types("utility, license")) == ["license", "utility"]
    require_bill_type_permission(clerk, "utility")
    with pytest.raises(HTTPException) as denied:
        require_bill_type_permission(clerk, "license")
    assert denied.value.status_code == 403


def test_every_bill_type_links_to_a_page_in_the_menu():
    from app.payments.bills import bill_ledger_route
    from app.modules import register_builtin_modules
    from app.registry import get_all_registered_modules

    register_builtin_modules()
    sections = {i["section"] for m in get_all_registered_modules() for g in m.nav_groups for i in g["items"]}
    for bill_type in ("utility", "citation", "license", "misc"):
        assert bill_ledger_route(bill_type) in sections
    assert not any(s.startswith("billing") for s in sections)


def test_licensing_staff_can_view_and_take_payment_on_license_and_misc_bills(admin_client, licensing_clerk):
    for bill_type in ("license", "misc"):
        bill = _bill(admin_client, bill_type, f"LIC-{bill_type}-{uuid.uuid4().hex[:6]}")
        listed = licensing_clerk.get("/api/payments/bills", params={"bill_type": "license,misc", "q": bill["reference_number"]})
        assert listed.status_code == 200, listed.text
        assert [b["id"] for b in listed.json()] == [bill["id"]]
        paid = licensing_clerk.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "25.00"})
        assert paid.status_code == 200, paid.text


def test_licensing_staff_cannot_reach_utility_or_citation_bills(admin_client, licensing_clerk):
    for bill_type in ("utility", "citation"):
        bill = _bill(admin_client, bill_type, f"NOLIC-{bill_type}-{uuid.uuid4().hex[:6]}")
        url = f"/api/payments/bills/{bill['id']}"
        assert licensing_clerk.get("/api/payments/bills", params={"bill_type": bill_type}).status_code == 403
        assert licensing_clerk.get("/api/payments/reconciliation", params={"bill_type": bill_type}).status_code == 403
        assert licensing_clerk.get(f"{url}/receipt.pdf").status_code == 403
        assert licensing_clerk.post(f"{url}/record-payment", json={"payment_amount": "5.00"}).status_code == 403
        assert licensing_clerk.delete(url).status_code == 403
    mine = licensing_clerk.get("/api/payments/bills", params={"limit": 500})
    assert mine.status_code == 200, mine.text
    assert {b["bill_type"] for b in mine.json()} <= {"license", "misc"}
    assert agree(licensing_clerk, "PUT", "/api/payments/automation-settings", json={}).status_code == 403


def test_license_ledger_is_in_the_licensing_clerks_menu(licensing_clerk):
    res = licensing_clerk.get("/api/modules")
    assert res.status_code == 200, res.text
    assert '"license-fees"' in res.text
