"""API tests for sending draft minutes to a subsequent agenda for approval."""
from __future__ import annotations


def test_send_minutes_to_subsequent_agenda_for_approval(admin_client):
    src = admin_client.post(
        "/api/agendas",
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

    tgt = admin_client.post(
        "/api/agendas",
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
