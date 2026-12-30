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

"""Minutes."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

from tests.support.paths import REPO
from tests.support.questions import agree

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


def test_send_minutes_to_subsequent_agenda_for_approval(admin_client):
    src = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "August Regular Meeting", "body": "City Council", "meeting_date": "2026-08-12"},
    )
    assert src.status_code in (200, 201), src.text
    src_id = src.json()["id"]

    # Add an item and save draft minutes notes
    it_res = admin_client.post(
        f"/api/agendas/{src_id}/items",
        json={"title": "Call to Order", "section": "Call to Order"},
    )
    assert it_res.status_code in (200, 201), it_res.text

    tgt = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "September Regular Meeting", "body": "City Council", "meeting_date": "2026-09-09"},
    )
    assert tgt.status_code in (200, 201), tgt.text
    tgt_id = tgt.json()["id"]

    # Reject sending to self
    same = admin_client.post(
        f"/api/agendas/{src_id}/minutes/send-for-approval",
        json={"target_agenda_id": src_id},
    )
    assert same.status_code == 400

    # Send draft minutes to target agenda
    res = admin_client.post(
        f"/api/agendas/{src_id}/minutes/send-for-approval",
        json={"target_agenda_id": tgt_id, "section": "Consent Agenda"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["ok"] is True
    assert data["target_agenda_id"] == tgt_id

    # Verify target agenda has the item and attached PDF document
    tgt_detail = admin_client.get(f"/api/agendas/{tgt_id}").json()
    added = next(i for i in tgt_detail["items"] if i["id"] == data["item_id"])
    assert added["section"] == "Consent Agenda"
    assert "August Regular Meeting" in added["title"]
    assert added["recommended_motion"]
    assert len(added["documents"]) == 1
    doc_id = added["documents"][0]["id"]

    pdf_res = admin_client.get(f"/api/agendas/{tgt_id}/documents/{doc_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")


class MinutesTests(unittest.TestCase):
    def test_send_minutes_demo_mode_blocked(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.agendas import minutes as pc
        from fastapi import HTTPException

        body = pc.SendMinutesForApprovalIn(target_agenda_id=2)
        with patch.object(pc, "require_not_demo_mode", side_effect=HTTPException(status_code=403, detail="Demo mode")):
            with self.assertRaises(HTTPException) as ctx:
                pc.send_minutes_for_approval(1, body, user={"username": "clerk", "role": "staff", "id": 1})
            self.assertEqual(ctx.exception.status_code, 403)
