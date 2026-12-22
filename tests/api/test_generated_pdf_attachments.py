"""Packet attachment links, image descriptions and placeholder alt text (A11y documents review)."""
from __future__ import annotations

import uuid

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _agenda_with_item(client) -> tuple[int, int]:
    res = client.post(
        "/api/agendas",
        json={"title": f"Meeting {uuid.uuid4().hex[:6]}", "body": "City Council", "meeting_date": "2027-03-01"},
    )
    assert res.status_code == 201, res.text
    agenda_id = res.json()["id"]
    res = client.post(f"/api/agendas/{agenda_id}/items", json={"title": "Item", "section": "New Business"})
    return agenda_id, res.json()["items"][0]["id"]


def _upload(client, agenda_id, item_id, name, data, **fields):
    res = client.post(
        f"/api/agendas/{agenda_id}/items/{item_id}/documents",
        files={"file": (name, data)},
        data={"override_reason": "Test upload of an untagged file", **fields},
    )
    assert res.status_code == 201, res.text
    return [d for d in res.json()["items"][0]["documents"] if d["filename"] == name][0]


def _pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    return doc.tobytes()


def test_pdf_attachment_is_public_only_once_the_agenda_is(admin_client, api_app):
    from fastapi.testclient import TestClient

    anon = TestClient(api_app)
    agenda_id, item_id = _agenda_with_item(admin_client)
    pdf = _upload(admin_client, agenda_id, item_id, "plan.pdf", _pdf())
    text = _upload(admin_client, agenda_id, item_id, "note.txt", b"Internal note")
    url = f"/api/agendas/public/{agenda_id}/documents/{pdf['id']}/file"

    assert anon.get(url).status_code == 404
    assert admin_client.get(url).status_code == 200  # staff previewing a draft packet

    res = admin_client.patch(f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"})
    assert res.status_code == 200, res.text
    res = anon.get(url)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    # only PDFs, and only through their own agenda
    assert anon.get(f"/api/agendas/public/{agenda_id}/documents/{text['id']}/file").status_code == 404
    other_id, _ = _agenda_with_item(admin_client)
    assert anon.get(f"/api/agendas/public/{other_id}/documents/{pdf['id']}/file").status_code == 404


def test_publishing_needs_a_description_for_attached_pictures(admin_client):
    agenda_id, item_id = _agenda_with_item(admin_client)
    doc = _upload(admin_client, agenda_id, item_id, "site.png", PNG)

    res = admin_client.patch(f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"})
    assert res.status_code == 400 and "image description" in res.json()["detail"]
    res = admin_client.patch(f"/api/agendas/{agenda_id}", json={"scheduled_publish_at": "2030-01-01T00:00:00Z"})
    assert res.status_code == 400

    res = admin_client.patch(
        f"/api/agendas/{agenda_id}/items/{item_id}/documents/{doc['id']}",
        json={"alt_text": "Site plan with a 12 foot setback from Lake Street"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["items"][0]["documents"][0]["alt_text"].startswith("Site plan")
    res = admin_client.patch(f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"})
    assert res.status_code == 200, res.text


def test_notice_picture_needs_a_description_to_be_published(admin_client):
    title = f"Flyer {uuid.uuid4().hex[:6]}"
    published = admin_client.post("/api/notices", json={"title": title}).json()
    url = f"/api/notices/{published['id']}/attachment"
    res = admin_client.post(url, files={"file": ("flyer.png", PNG)})
    assert res.status_code == 400 and "image description" in res.json()["detail"]
    res = admin_client.post(url, files={"file": ("flyer.png", PNG)}, data={"alt_text": "Flyer: open house May 3"})
    assert res.status_code == 200 and res.json()["attachment_alt"] == "Flyer: open house May 3"

    draft = admin_client.post("/api/notices", json={"title": title, "is_published": False}).json()
    res = admin_client.post(f"/api/notices/{draft['id']}/attachment", files={"file": ("flyer.png", PNG)})
    assert res.status_code == 200, res.text
    res = admin_client.patch(f"/api/notices/{draft['id']}", json={"is_published": True})
    assert res.status_code == 400
    res = admin_client.patch(
        f"/api/notices/{draft['id']}", json={"is_published": True, "attachment_alt": "Flyer: open house May 3"}
    )
    assert res.status_code == 200, res.text


def test_placeholder_alt_text_is_warned_about_and_not_published(admin_client, api_app):
    from fastapi.testclient import TestClient

    prefix = f"Ch {uuid.uuid4().hex[:6]}"
    chapter = admin_client.post(
        "/api/codification/chapters", json={"code_prefix": prefix, "title": "Land", "is_published": True}
    ).json()
    res = admin_client.post(
        "/api/codification/sections",
        json={
            "chapter_id": chapter["id"], "section_number": "900", "title": "Flood", "is_published": True,
            "body": "![alternative text](/api/codification/images/1/0123456789ab.png)",
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["warnings"]
    public = TestClient(api_app).get("/api/codification/public").json()
    body = [s["body"] for c in public["chapters"] if c["id"] == chapter["id"] for s in c["sections"]][0]
    assert "alternative text" not in body and "without a description" in body
