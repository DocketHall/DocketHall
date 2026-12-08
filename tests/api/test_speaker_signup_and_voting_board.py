"""API tests for Public Speaker Sign-Up queue and Live Electronic Voting Board."""
from __future__ import annotations


def test_public_speaker_signup_and_live_voting_board(admin_client, anon_client):
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Regular Council Meeting", "meeting_date": "2026-12-15", "body": "City Council"},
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
    pub = admin_client.patch(f"/api/agendas/{agenda_id}", json={"status": final_cat})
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
