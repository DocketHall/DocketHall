# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Text alternatives for meeting recordings and blog cover images."""
import io
import uuid

VIDEO = "https://www.youtube.com/watch?v=abcdef12345"
VTT = b"WEBVTT\n\n00:00.000 --> 00:02.000\nCall to order.\n"


def _agenda(client, **media):
    body = {"title": f"Meeting {uuid.uuid4().hex[:6]}", "body": "City Council", "meeting_date": "2027-03-01"}
    res = client.post("/api/agendas", json=body)
    assert res.status_code == 201, res.text
    agenda_id = res.json()["id"]
    if media:
        assert client.patch(f"/api/agendas/{agenda_id}", json=media).status_code == 200
    return agenda_id


def _patch(client, agenda_id, **fields):
    return client.patch(f"/api/agendas/{agenda_id}", json=fields)


def _finalize(client, agenda_id):
    return _patch(client, agenda_id, status="Finalized Agendas")


def test_video_needs_reviewed_captions_before_publishing(admin_client, anon_client):
    aid = _agenda(admin_client, media_url=VIDEO, media_type="video")
    res = _finalize(admin_client, aid)
    assert res.status_code == 400 and "captions" in res.json()["detail"]

    res = admin_client.post(f"/api/agendas/{aid}/captions", files={"file": ("m.txt", io.BytesIO(b"hello"), "text/plain")})
    assert res.status_code == 400
    res = admin_client.post(f"/api/agendas/{aid}/captions", files={"file": ("m.vtt", io.BytesIO(VTT), "text/vtt")})
    assert res.status_code == 200, res.text
    assert res.json()["media_captions_name"] == "m.vtt"
    assert _finalize(admin_client, aid).status_code == 400  # uploaded is not reviewed

    assert _patch(admin_client, aid, media_captions_confirmed=True).status_code == 200
    assert _finalize(admin_client, aid).status_code == 200
    assert anon_client.get(f"/api/agendas/public/{aid}").json()["has_captions"] is True
    captions = anon_client.get(f"/api/agendas/public/{aid}/captions.vtt")
    assert captions.status_code == 200 and captions.headers["content-type"].startswith("text/vtt")

    # A ready recording cannot be made unready, and a new one needs its own review.
    assert _patch(admin_client, aid, media_captions_confirmed=False).status_code == 400
    assert _patch(admin_client, aid, media_url=VIDEO + "x").status_code == 400
    assert _patch(admin_client, aid, media_url=VIDEO + "x", media_captions_confirmed=True).status_code == 200
    assert admin_client.get(f"/api/agendas/{aid}").json()["media_captions_name"] == ""


def test_audio_needs_a_transcript(admin_client, anon_client):
    aid = _agenda(admin_client, media_url="https://example.org/m.mp3", media_type="audio")
    assert _patch(admin_client, aid, media_captions_confirmed=True).status_code == 200
    res = _finalize(admin_client, aid)
    assert res.status_code == 400 and "transcript" in res.json()["detail"]
    assert _patch(admin_client, aid, media_transcript="Mayor: welcome.").status_code == 200
    assert _finalize(admin_client, aid).status_code == 200
    assert anon_client.get(f"/api/agendas/public/{aid}").json()["media_transcript"] == "Mayor: welcome."
    row = next(a for a in anon_client.get("/api/agendas/public").json()["items"] if a["id"] == aid)
    assert row["has_transcript"] is True and row["has_captions"] is False


def test_records_published_before_the_rule_stay_editable(admin_client):
    aid = _agenda(admin_client)
    assert _finalize(admin_client, aid).status_code == 200
    from app.db import pool
    from app.tenancy import tenant_context

    with tenant_context("default", "public"), pool.connection() as conn:
        conn.execute("UPDATE agendas SET media_url = %s, media_type = 'video' WHERE id = %s", (VIDEO, aid))
    assert _patch(admin_client, aid, title="Renamed").status_code == 200
    assert _patch(admin_client, aid, media_transcript="Partial").status_code == 200


def test_blog_cover_description(admin_client, anon_client):
    cat = admin_client.post("/api/blog/categories", json={"name": f"Covers {uuid.uuid4().hex[:6]}", "is_public": True}).json()
    res = admin_client.post("/api/blog/posts", json={
        "category_id": cat["id"], "title": "Fair", "body": "Text", "is_published": True, "image_alt": "Fair on 3 May",
    })
    assert res.status_code == 201, res.text
    post = res.json()
    assert post["image_alt"] == "Fair on 3 May" and post["image_decorative"] is False
    public = anon_client.get(f"/api/blog/public/posts/{post['slug']}").json()["post"]
    assert public["image_alt"] == "Fair on 3 May"
    changed = admin_client.patch(f"/api/blog/posts/{post['id']}", json={"image_decorative": True}).json()
    assert changed["image_alt"] == "" and changed["image_decorative"] is True
