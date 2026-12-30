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

"""Live meeting."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import MagicMock, patch

from tests.support.agendas import COMING
from app.modules.agendas import live_meeting

from tests.support.rows import row
from tests.support.paths import REPO
from tests.support.questions import agree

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


def test_public_speaker_signup_enforces_per_agenda_cap(admin_client, anon_client, monkeypatch):
    r_ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Speaker Cap Test", "meeting_date": COMING, "body": "City Council"},
    )
    assert r_ag.status_code in (200, 201), r_ag.text
    agenda_id = r_ag.json()["id"]
    prefs = admin_client.get("/api/agendas/preferences").json()
    final_cat = next(
        (c["name"] for c in prefs.get("categories", []) if c.get("warn_on_leave") or c["name"].lower().startswith("final")),
        "Finalized",
    )
    pub = agree(admin_client, "PATCH", f"/api/agendas/{agenda_id}", json={"status": final_cat})
    assert pub.status_code == 200, pub.text

    monkeypatch.setattr(live_meeting, "MAX_PUBLIC_SPEAKERS_PER_AGENDA", 2)
    monkeypatch.setattr(live_meeting, "MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL", 2)
    for name in ("Pat Doe", "Sam Roe"):
        r = anon_client.post(
            f"/api/agendas/public/{agenda_id}/speakers",
            json={"speaker_name": name, "phone": "555-0100", "stance": "neutral"},
        )
        assert r.status_code == 201, r.text

    r_over = anon_client.post(
        f"/api/agendas/public/{agenda_id}/speakers",
        json={"speaker_name": "Resident Overflow", "phone": "555-0100", "stance": "neutral"},
    )
    assert r_over.status_code == 429


def test_public_speaker_signup_and_live_voting_board(admin_client, anon_client):
    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Regular Council Meeting", "meeting_date": COMING, "body": "City Council"},
    )
    assert ag.status_code in (200, 201), ag.text
    agenda_id = ag.json()["id"]

    it1 = admin_client.post(
        f"/api/agendas/{agenda_id}/items",
        json={"title": "Park Bond Resolution", "section": "New Business", "recommended_motion": "Approve resolution"},
    )
    assert it1.status_code in (200, 201), it1.text
    item_id = it1.json()["items"][-1]["id"]

    prefs = admin_client.get("/api/agendas/preferences").json()
    final_cat = next(
        (c["name"] for c in prefs.get("categories", []) if c.get("warn_on_leave") or c["name"].lower().startswith("final")),
        "Finalized",
    )
    pub = agree(admin_client, "PATCH", f"/api/agendas/{agenda_id}", json={"status": final_cat})
    assert pub.status_code == 200, pub.text

    # Public resident signs up to speak
    sp1 = anon_client.post(
        f"/api/agendas/public/{agenda_id}/speakers",
        json={
            "agenda_item_id": item_id,
            "speaker_name": "Jordan Taylor",
            "organization": "Oak St Neighborhood",
            "email": "jordan@example.com",
            "stance": "in_favor",
            "topic_note": "Support park improvements",
        },
    )
    assert sp1.status_code == 201, sp1.text
    sp1_data = sp1.json()
    assert sp1_data["status"] == "waiting"
    assert sp1_data["queue_order"] == 1
    assert "email" not in sp1_data

    # Public speaker list hides email/phone
    pub_list = anon_client.get(f"/api/agendas/public/{agenda_id}/speakers")
    assert pub_list.status_code == 200
    assert len(pub_list.json()) == 1
    assert "email" not in pub_list.json()[0]

    # Staff adds walk-in speaker and calls first speaker up
    sp2 = admin_client.post(
        f"/api/agendas/{agenda_id}/speakers",
        json={"speaker_name": "Pat Morgan", "stance": "opposed"},
    )
    assert sp2.status_code == 201, sp2.text

    call1 = admin_client.patch(
        f"/api/agendas/{agenda_id}/speakers/{sp1_data['id']}",
        json={"status": "speaking"},
    )
    assert call1.status_code == 200
    assert call1.json()["status"] == "speaking"

    # Save roll-call vote on item 1 and broadcast on Live Voting Board
    vote_res = admin_client.patch(
        f"/api/agendas/{agenda_id}/items/{item_id}",
        json={
            "minutes_action": "Approved",
            "minutes_vote": "2-1",
            "minutes_roll_call": [
                {"member": "Alice", "vote": "aye"},
                {"member": "Bob", "vote": "aye"},
                {"member": "Carol", "vote": "nay"},
            ],
        },
    )
    assert vote_res.status_code == 200, vote_res.text

    lb_cfg = admin_client.patch(
        f"/api/agendas/{agenda_id}/live-board",
        json={"live_item_id": item_id, "live_board_active": True},
    )
    assert lb_cfg.status_code == 200, lb_cfg.text

    # Public Live Electronic Voting Board reflects active item, tally, active speaker, and waiting queue
    board = anon_client.get(f"/api/agendas/public/{agenda_id}/live-board")
    assert board.status_code == 200, board.text
    b = board.json()
    assert b["live_board_active"] is True
    assert b["active_item"]["id"] == item_id
    assert b["active_item"]["tally"] == {"aye": 2, "nay": 1, "abstain": 0}
    assert b["active_speaker"]["speaker_name"] == "Jordan Taylor"
    assert len(b["waiting_speakers"]) == 1
    assert b["waiting_speakers"][0]["speaker_name"] == "Pat Morgan"


class LiveMeetingTests(unittest.TestCase):
    def test_add_staff_speaker_rejects_foreign_agenda_item_and_allows_owned_item(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.agendas import live_meeting as sb
        from fastapi import HTTPException

        class _ForeignItemConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM agendas WHERE id = %s" in s:
                    res.fetchone.return_value = (1,)
                elif "FROM agenda_items WHERE id = %s AND agenda_id = %s" in s:
                    res.fetchone.return_value = None
                elif "INSERT INTO agenda_speakers" in s:
                    raise AssertionError("Must not insert speaker for foreign agenda_item_id")
                return res

        fake_pool = MagicMock()
        fake_pool.connection.return_value = _ForeignItemConn()
        body = sb.StaffSpeakerIn(speaker_name="Jordan Lee", agenda_item_id=999)
        user = {"username": "clerk", "role": "admin_staff"}

        with patch.object(sb, "pool", fake_pool):
            with self.assertRaises(HTTPException) as ctx:
                sb.add_staff_speaker(agenda_id=1, body=body, user=user)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("does not belong", ctx.exception.detail.lower())

        class _OwnedItemConn(_FakeConnBase):
            def execute(self, q, params=()):
                s = str(q)
                res = MagicMock()
                if "FROM agendas WHERE id = %s" in s or "FROM agenda_items WHERE id = %s AND agenda_id = %s" in s or "COALESCE(MAX(queue_order)" in s:
                    res.fetchone.return_value = (1,)
                elif "INSERT INTO agenda_speakers" in s:
                    res.fetchone.return_value = row(id=55)
                else:
                    res.fetchone.return_value = row(id=55, agenda_id=1, agenda_item_id=10, speaker_name="Jordan Lee", organization="", email="", phone="", stance="neutral", topic_note="", queue_order=1, status="waiting", speaking_seconds=180, created_at=None, item_title="Budget", item_position=2, queue_place=1)
                return res

        fake_pool.connection.return_value = _OwnedItemConn()
        ok_body = sb.StaffSpeakerIn(speaker_name="Jordan Lee", agenda_item_id=10)
        with (
            patch.object(sb, "pool", fake_pool),
            patch.object(sb, "record_audit"),
        ):
            out = sb.add_staff_speaker(agenda_id=1, body=ok_body, user=user)
        self.assertEqual(out["id"], 55)
        self.assertEqual(out["agenda_item_id"], 10)
