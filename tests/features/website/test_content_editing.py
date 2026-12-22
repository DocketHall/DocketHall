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

"""Content editing."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest

_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)

# ------------------------------------------------------------------ Gallery
def _album(client, title):
    return client.post("/api/gallery/albums", json={"title": title, "is_public": True}).json()["id"]

def _photo(client, album_id, **data):
    res = client.post(
        f"/api/gallery/albums/{album_id}/photos",
        data={"title": "P", "alt_text": "A park", **data},
        files={"file": ("p.png", _PNG_1X1, "image/png")},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]

# ------------------------------------------------------------------ Forms
def _form(client, **over):
    body = {
        "title": "Park survey",
        "form_kind": "poll",
        "is_public": True,
        "allow_anonymous": True,
        "show_poll_results": True,
        "fields": [{"key": "q1", "label": "Which park?", "type": "radio", "options": ["North", "South"]}],
    }
    body.update(over)
    res = client.post("/api/forms", json=body)
    assert res.status_code == 201, res.text
    return res.json()

# ------------------------------------------------------------------ Help guides
def _restart_docs():
    from app import docs
    from app.tenancy import tenant_context

    with tenant_context("default", "public"):
        docs.bootstrap()

def _slugs(client, url="/api/docs"):
    return [d["slug"] for d in client.get(url).json()]

# ------------------------------------------------------------------ Subscriptions
_SMTP = ("smtp.example.com", 587, "city@example.com", "pw", "")


def test_forms_and_pages_third_same_day_slug_collision(admin_client):
    title = f"Collision {uuid.uuid4().hex[:6]}"
    form_ids = []
    page_ids = []
    try:
        for _ in range(3):
            f_res = admin_client.post(
                "/api/forms",
                json={
                    "title": title,
                    "fields": [{"label": "Note"}, {"key": "email", "label": "Email", "type": "email"}],
                },
            )
            assert f_res.status_code == 201
            form_ids.append(f_res.json()["id"])

            p_res = admin_client.post("/api/pages", json={"title": title, "body": "Body"})
            assert p_res.status_code == 201
            page_ids.append(p_res.json()["id"])

        csv_res = admin_client.get(f"/api/forms/{form_ids[0]}/submissions.csv")
        assert csv_res.status_code == 200
        header = csv_res.text.splitlines()[0]
        assert "Email" in header
    finally:
        for fid in form_ids:
            admin_client.delete(f"/api/forms/{fid}")
        for pid in page_ids:
            admin_client.delete(f"/api/pages/{pid}")


def test_legal_and_accessibility_templates_seed_idempotently(admin_client, anon_client):
    """Seeding legal & accessibility templates creates hidden drafts once and skips on repeat."""
    tpls = admin_client.get("/api/pages/legal-templates")
    assert tpls.status_code == 200
    assert len(tpls.json()) == 3

    s1 = admin_client.post("/api/pages/seed-legal-templates")
    assert s1.status_code == 200
    assert set(s1.json()["created"]) == {"accessibility-statement", "privacy-policy", "terms-of-use"}

    s2 = admin_client.post("/api/pages/seed-legal-templates")
    assert s2.status_code == 200
    assert s2.json()["created"] == []
    assert set(s2.json()["skipped"]) == {"accessibility-statement", "privacy-policy", "terms-of-use"}

    pub = anon_client.get("/api/pages/public")
    assert pub.status_code == 200
    slugs = {p["slug"] for p in pub.json().get("pages", [])}
    # The templates contain placeholders, so residents must not see them until staff publish them.
    assert not {"accessibility-statement", "privacy-policy", "terms-of-use"} & slugs
    seeded = [p for p in admin_client.get("/api/pages").json() if p["slug"] == "privacy-policy"]
    assert admin_client.patch(f"/api/pages/{seeded[0]['id']}", json={"is_public": True}).status_code == 200
    slugs = {p["slug"] for p in anon_client.get("/api/pages/public").json()["pages"]}
    assert "privacy-policy" in slugs


def test_public_album_never_uses_a_hidden_cover(admin_client, anon_client):
    aid = _album(admin_client, "Cover check")
    cover = _photo(admin_client, aid, set_as_cover="true")
    other = _photo(admin_client, aid)

    def public_covers():
        listed = next(a for a in anon_client.get("/api/gallery/public/albums").json() if a["id"] == aid)
        return {listed["cover_image_url"], anon_client.get(f"/api/gallery/public/albums/{aid}").json()["cover_image_url"]}

    assert public_covers() == {f"/api/gallery/public/photos/{cover}/image"}
    admin_client.patch(f"/api/gallery/photos/{cover}", json={"is_published": False})
    assert public_covers() == {f"/api/gallery/public/photos/{other}/image"}
    admin_client.patch(f"/api/gallery/photos/{other}", json={"is_published": False})
    assert public_covers() == {""}


def test_photo_dates_change_only_when_sent(admin_client):
    aid = _album(admin_client, "Dates")
    later = (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()
    pid = _photo(admin_client, aid, publish_at=later, expires_at="2099-01-01")
    kept = admin_client.patch(f"/api/gallery/photos/{pid}", json={"title": "New"}).json()
    assert kept["expires_at"] == "2099-01-01"
    assert datetime.fromisoformat(kept["publish_at"]) > datetime.now(timezone.utc)
    out = admin_client.patch(f"/api/gallery/photos/{pid}", json={"publish_at": None, "expires_at": None}).json()
    assert out["expires_at"] is None
    assert datetime.fromisoformat(out["publish_at"]) <= datetime.now(timezone.utc) + timedelta(seconds=5)


def test_photo_list_pages(admin_client):
    aid = _album(admin_client, "Paging")
    ids = {_photo(admin_client, aid) for _ in range(3)}
    params = {"album_id": aid, "limit": 2}
    first = admin_client.get("/api/gallery/photos", params=params).json()
    second = admin_client.get("/api/gallery/photos", params={**params, "offset": 2}).json()
    assert (len(first), len(second)) == (2, 1)
    assert {p["id"] for p in first + second} == ids


def test_poll_results_name_their_questions(admin_client, anon_client):
    form = _form(admin_client)
    key = form["fields"][0]["key"]
    res = anon_client.post(f"/api/forms/public/{form['id']}/submit", json={"responses": {key: "North"}})
    assert res.status_code in (200, 201), res.text
    assert res.json()["poll_results"]["labels"] == {key: "Which park?"}


def test_poll_answers_are_counted_by_the_database(admin_client, anon_client):
    from app import forms
    from app.db import pool

    form = _form(admin_client)
    for answer in ["North"] * 3 + ["South"]:
        anon_client.post(f"/api/forms/public/{form['id']}/submit", json={"responses": {"q1": answer}})
    fetched = []

    class Watched:
        def __init__(self, conn):
            self.conn = conn

        def execute(self, *args):
            rows = self.conn.execute(*args).fetchall()
            fetched.extend(rows)
            return type("Result", (), {"fetchone": lambda _: rows[0], "fetchall": lambda _: rows})()

    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO city_form_submissions (form_id, responses) VALUES (%s, '{\"q1\": \"Elsewhere\"}'), (%s, '[]')",
            (form["id"], form["id"]),
        )
        out = forms._compute_poll_results(Watched(conn), form["id"], form["fields"])
    assert (out["total_votes"], out["tallies"]) == (6, {"q1": {"North": 3, "South": 1}})
    assert len(fetched) == 4  # the total, and one row for each different answer


def test_form_closing_date_follows_the_city_and_can_be_cleared(admin_client, anon_client):
    form = _form(admin_client, closes_at="2030-01-10")

    def listed():
        return any(f["id"] == form["id"] for f in anon_client.get("/api/forms/public").json())

    with patch("app.forms.city_today", return_value=date(2030, 1, 10)):
        assert listed()
    with patch("app.forms.city_today", return_value=date(2030, 1, 11)):
        assert not listed()
        assert anon_client.post(f"/api/forms/public/{form['id']}/submit", json={"responses": {}}).status_code == 404
    url = f"/api/forms/{form['id']}"
    assert admin_client.patch(url, json={"title": "Renamed"}).json()["closes_at"] == "2030-01-10"
    assert admin_client.patch(url, json={"closes_at": None}).json()["closes_at"] is None
    assert admin_client.patch(url, json={"title": "  "}).status_code == 400


def test_form_submissions_page(admin_client, anon_client):
    form = _form(admin_client)
    key = form["fields"][0]["key"]
    for _ in range(3):
        anon_client.post(f"/api/forms/public/{form['id']}/submit", json={"responses": {key: "South"}})
    url = f"/api/forms/{form['id']}/submissions"
    first = admin_client.get(url, params={"limit": 2}).json()
    second = admin_client.get(url, params={"limit": 2, "offset": 2}).json()
    assert (len(first), len(second)) == (2, 1)
    assert not {s["id"] for s in first} & {s["id"] for s in second}


def test_deleted_and_renamed_guides_stay_that_way_after_restart(admin_client, anon_client):
    by_slug = {d["slug"]: d for d in admin_client.get("/api/docs").json()}
    gone, renamed = by_slug["complaints-guide"], by_slug["permits-guide"]
    assert admin_client.delete(f"/api/docs/{gone['id']}").status_code == 204
    body = {k: renamed[k] for k in ("title", "category", "audience", "sort_order", "body", "is_published")}
    assert admin_client.put(f"/api/docs/{renamed['id']}", json={**body, "slug": "our-permits"}).status_code == 200

    _restart_docs()
    slugs = _slugs(admin_client)
    assert "complaints-guide" not in slugs
    assert "permits-guide" not in slugs
    assert "our-permits" in slugs
    assert "getting-started" in slugs
    assert "complaints-guide" not in _slugs(anon_client, "/api/docs/public")

    # The address can be used again.
    again = admin_client.post("/api/docs", json={"title": "Complaints", "slug": "complaints-guide", "sort_order": 0})
    assert again.status_code == 201, again.text
    assert again.json()["sort_order"] == 0
    assert _slugs(admin_client).count("complaints-guide") == 1


@pytest.mark.parametrize(
    ("smtp", "allowed", "queued", "sent"),
    [(_SMTP, True, True, True), (None, True, True, False), (_SMTP, False, True, False), (_SMTP, True, False, False)],
)
def test_subscribe_reports_whether_an_email_was_sent(anon_client, smtp, allowed, queued, sent):
    with (
        patch("app.subscriptions._get_smtp_config", return_value=smtp),
        patch("app.subscriptions.check_public_confirm_email_rate_limit", return_value=allowed),
        patch("app.subscriptions._submit_subscription_job", return_value=queued),
    ):
        res = anon_client.post("/api/subscriptions/subscribe", json={"email": "sub@example.com", "topics": ["notices"]})
    assert res.status_code == 200, res.text
    assert res.json()["email_sent"] is sent
    assert res.json()["message"].startswith("Confirmation email sent") is sent


def test_location_coordinates_can_be_cleared_and_omitted_ones_stay(admin_client):
    made = admin_client.post("/api/directory/locations", json={"name": "Mill", "latitude": 45.5, "longitude": -90.25}).json()
    url = f"/api/directory/locations/{made['id']}"
    kept = admin_client.patch(url, json={"hours": "Daily"}).json()
    assert (kept["latitude"], kept["longitude"]) == (45.5, -90.25)
    cleared = admin_client.patch(url, json={"latitude": None, "longitude": None}).json()
    assert (cleared["latitude"], cleared["longitude"]) == (None, None)
    assert cleared["hours"] == "Daily"


@pytest.mark.parametrize(
    "path,body,field",
    [
        ("contacts", {"name": "Clerk"}, "name"),
        ("faqs", {"question": "When?"}, "question"),
        ("resources", {"name": "Shop"}, "name"),
        ("boards", {"board_name": "Parks"}, "board_name"),
        ("locations", {"name": "Park"}, "name"),
    ],
)
def test_directory_names_cannot_be_blanked(admin_client, path, body, field):
    made = admin_client.post(f"/api/directory/{path}", json=body).json()
    res = admin_client.patch(f"/api/directory/{path}/{made['id']}", json={field: "   "})
    assert res.status_code == 400
    rows = admin_client.get(f"/api/directory/{path}").json()
    assert next(r for r in rows if r["id"] == made["id"])[field] == body[field]
