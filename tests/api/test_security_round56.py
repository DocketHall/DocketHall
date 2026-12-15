"""Integration tests for Round 56 security hardening."""

from app.agendas import speakers_and_board


def test_public_speaker_signup_enforces_per_agenda_cap(admin_client, anon_client, monkeypatch):
    r_ag = admin_client.post(
        "/api/agendas",
        json={"title": "Speaker Cap Test", "meeting_date": "2026-06-01", "body": "City Council"},
    )
    assert r_ag.status_code in (200, 201), r_ag.text
    agenda_id = r_ag.json()["id"]
    prefs = admin_client.get("/api/agendas/preferences").json()
    final_cat = next(
        (c["name"] for c in prefs.get("categories", []) if c.get("warn_on_leave") or c["name"].lower().startswith("final")),
        "Finalized",
    )
    pub = admin_client.patch(f"/api/agendas/{agenda_id}", json={"status": final_cat})
    assert pub.status_code == 200, pub.text

    monkeypatch.setattr(speakers_and_board, "MAX_PUBLIC_SPEAKERS_PER_AGENDA", 2)
    for idx in range(2):
        r = anon_client.post(
            f"/api/agendas/public/{agenda_id}/speakers",
            json={"speaker_name": f"Resident {idx}", "stance": "neutral"},
        )
        assert r.status_code == 201, r.text

    r_over = anon_client.post(
        f"/api/agendas/public/{agenda_id}/speakers",
        json={"speaker_name": "Resident Overflow", "stance": "neutral"},
    )
    assert r_over.status_code == 429
