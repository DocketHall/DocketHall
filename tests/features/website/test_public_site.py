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

"""Public site."""

from __future__ import annotations

from fastapi import Response
import pytest

import unittest
from contextlib import contextmanager
from datetime import datetime, UTC
from unittest.mock import patch

from app.modules.communications.pages import content, routes
from app.modules.communications.pages.models import PagePatch, QuickLinkPatch
from fastapi import HTTPException
from tests.support.rows import row


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])


def test_public_cms_search_and_feeds(anon_client):
    for path in (
        "/api/blog/public",
        "/api/pages/public",
        "/api/calendar/public",
        "/api/directory/public",
        "/api/forms/public",
        "/api/notices/public",
        "/api/public/search?q=council",
        "/api/public/transparency",
        "/api/public/performance",
        "/api/subscriptions/topics",
    ):
        res = anon_client.get(path)
        assert res.status_code == 200, f"{path} failed: {res.status_code} {res.text}"

    rss = anon_client.get("/api/blog/rss.xml")
    assert rss.status_code == 200
    assert b"<rss" in rss.content

    ics = anon_client.get("/api/calendar/public/ics?kind=event&item_id=1")
    assert ics.status_code in (200, 404)
    if ics.status_code == 200:
        assert b"BEGIN:VCALENDAR" in ics.content

    perf_csv = anon_client.get("/api/public/performance.csv")
    assert perf_csv.status_code == 200
    assert "text/csv" in perf_csv.headers.get("content-type", "")


def test_the_public_figures_call_records_requests_what_everybody_does(anon_client):
    assert anon_client.post("/api/records/requests/public", json={"subject": "Paving bids"}).status_code == 201
    figures = anon_client.get("/api/public/performance.csv").text
    assert "Public Records Requests," in figures and "FOIA" not in figures


def test_admin_cms_reads_and_rbac(anon_client, applicant_client, admin_client):
    admin_paths = (
        "/api/blog/categories",
        "/api/blog/posts",
        "/api/blog/comments",
        "/api/pages",
        "/api/pages/quick-links",
        "/api/calendar/facilities",
        "/api/calendar/reservations",
        "/api/calendar/events",
        "/api/directory/contacts",
        "/api/directory/faqs",
        "/api/directory/resources",
        "/api/directory/boards",
        "/api/directory/locations",
        "/api/forms",
        "/api/notices",
        "/api/subscriptions",
    )
    for path in admin_paths:
        assert anon_client.get(path).status_code in (401, 403), f"anon blocked on {path}"
        assert applicant_client.get(path).status_code == 403, f"applicant 403 on {path}"
        res = admin_client.get(path)
        assert res.status_code == 200, f"admin failed on {path}: {res.status_code} {res.text}"


@pytest.mark.usefixtures("sample_city")
def test_directory_locations_crud_and_public(admin_client, anon_client):
    pub_before = anon_client.get("/api/directory/public")
    assert pub_before.status_code == 200
    assert len(pub_before.json()["locations"]) >= 1

    created = admin_client.post(
        "/api/directory/locations",
        json={
            "name": "Pine Ridge Nature Trail",
            "category": "Park & Trail",
            "address": "700 Pine Ridge Rd",
            "hours": "Dawn to Dusk",
            "amenities": "Trailhead, Restrooms, Bike Rack",
            "ada_accessible": True,
        },
    )
    assert created.status_code == 201, created.text
    loc_id = created.json()["id"]

    pub_dir = anon_client.get("/api/directory/public?q=Pine+Ridge").json()
    assert any(loc["id"] == loc_id for loc in pub_dir["locations"])

    patched = admin_client.patch(f"/api/directory/locations/{loc_id}", json={"hours": "Daily 6am-9pm"})
    assert patched.status_code == 200
    assert patched.json()["hours"] == "Daily 6am-9pm"

    assert admin_client.delete(f"/api/directory/locations/{loc_id}").status_code == 200


class PublicSiteTests(unittest.TestCase):
    def test_get_public_pages_omits_updated_by(self):
        now = datetime.now(UTC)
        page_row = row(
            id=1, slug="about", title="About Us", summary="Summary", body="Body", category="General", sort_order=1,
            is_public=True, updated_by="internal_staff", created_at=now, updated_at=now,
        )
        self.assertEqual(content.shown_page(page_row)["updated_by"], "internal_staff")
        self.assertNotIn("updated_by", content.shown_page(page_row, public_only=True))

        conn = _FakeConn([
            [page_row],
            [],
        ])

        @contextmanager
        def _ctx():
            yield conn

        with patch.object(content, "pool", type("_P", (), {"connection": staticmethod(_ctx)})()):
            out = routes.get_public_pages(Response(), q="")
        self.assertEqual(len(out["pages"]), 1)
        self.assertNotIn("updated_by", out["pages"][0])

    def test_update_page_and_quick_link_reject_whitespace_only_labels(self):
        with (
            patch.object(routes, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_page,
        ):
            routes.update_page(1, PagePatch(title="   "), {"username": "staff"})
        self.assertEqual(ctx_page.exception.status_code, 400)

        with (
            patch.object(routes, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx_link,
        ):
            routes.update_quick_link(1, QuickLinkPatch(label="   "), {"username": "staff"})
        self.assertEqual(ctx_link.exception.status_code, 400)
