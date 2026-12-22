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

"""Assets."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock

from tests.support.paths import REPO

ROOT = REPO


def test_asset_inventory_pm_generation_and_completion_sync(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/complaints/assets").status_code == 401
    assert applicant_client.get("/api/complaints/assets").status_code == 403

    old_date = (date.today() - timedelta(days=60)).isoformat()
    created = admin_client.post(
        "/api/complaints/assets",
        json={
            "name": "Oak & Main Hydrant",
            "category": "Water & Hydrants",
            "location": "Oak St & Main St",
            "status": "operational",
            "condition": "good",
            "maintenance_interval_days": 30,
            "last_maintained_at": old_date,
        },
    )
    assert created.status_code == 201, created.text
    asset = created.json()
    assert asset["asset_tag"].startswith("AST-")
    assert asset["is_pm_due"] is True

    # Generate PM work orders
    gen1 = admin_client.post("/api/complaints/assets/generate-pm-orders")
    assert gen1.status_code == 200, gen1.text
    assert gen1.json()["created_count"] >= 1
    wo = next(w for w in gen1.json()["work_orders"] if w["asset_record_id"] == asset["id"])
    assert wo["asset_id"] == asset["asset_tag"]

    # Second run does not duplicate open PM work order
    gen2 = admin_client.post("/api/complaints/assets/generate-pm-orders")
    assert gen2.status_code == 200
    assert not any(w["asset_record_id"] == asset["id"] for w in gen2.json()["work_orders"])

    # Completing the work order updates last_maintained_at and advances next_maintenance_due
    comp = admin_client.patch(
        f"/api/complaints/work-orders/{wo['id']}",
        json={"status": "completed", "completion_notes": "Flushed and inspected"},
    )
    assert comp.status_code == 200, comp.text

    after = admin_client.get("/api/complaints/assets").json()["items"]
    updated_asset = next(a for a in after if a["id"] == asset["id"])
    assert updated_asset["last_maintained_at"] == date.today().isoformat()
    assert updated_asset["is_pm_due"] is False


class AssetsTests(unittest.TestCase):
    def test_work_order_foreign_key_violation_handled(self):
        from app.complaints.public import WorkOrderIn, _create_work_order_row
        from fastapi import HTTPException

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            _create_work_order_row(
                mock_conn,
                WorkOrderIn(description="Fix sign", asset_record_id=999999),
            )
        self.assertEqual(ctx.exception.status_code, 400)

        pub_src = (ROOT / "api" / "app" / "complaints" / "public.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(pub_src.count("except ForeignKeyViolation as exc:"), 2)
