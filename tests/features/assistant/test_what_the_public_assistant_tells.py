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


"""The assistant and link previews leave out switched-off features, and residents do not see spending."""

import json

import pytest
from app.ai_assistant import providers
from tests.support.assistant import PUBLIC, command, done, run, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree


def switch_off(module, *features):
    sql("UPDATE core_modules SET features = features || %s::jsonb WHERE module_id = %s", json.dumps(dict.fromkeys(features, False)), module)


@pytest.fixture()
def bid_and_post(admin_client):
    notice = agree(admin_client, "POST", "/api/notices", json={"title": "Zebra bid", "category": "bid", "summary": "zebra", "body": "zebra"}).json()["id"]
    category = ok(admin_client.post("/api/blog/categories", json={"name": "News"}), 201)["id"]
    res = agree(admin_client, "POST", "/api/blog/posts", json={"title": "Zebra post", "body": "zebra", "is_published": True, "category_id": category})
    assert res.status_code < 300, res.text
    return notice


def told(tool, **args):
    return json.dumps(run(tool, PUBLIC, **args), default=str)


def test_switched_off_notices_and_blog_are_not_found(bid_and_post, anon_client):
    preview = f"/api/public/share-card?path=/notices/{bid_and_post}"
    assert "Zebra bid" in told("list_notices") and "Zebra bid" in anon_client.get(preview).text
    found = told("search_portal_info", query="zebra")
    assert "Zebra bid" in found and "Zebra post" in found
    switch_off("communications", "bids", "blog")
    assert "Zebra" not in told("list_notices") + told("search_portal_info", query="zebra") + told("list_blog_posts")
    assert "Zebra bid" not in anon_client.get(preview).text


def test_council_proposals_are_closed_when_switched_off(api_client):
    done("list_council_submissions", staff("agendas.submit"))
    switch_off("agendas", "council_submissions")
    assert run("list_council_submissions", staff("agendas.submit"))["ok"] is False


def test_residents_are_not_told_the_spending_limit(anon_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-12345")
    monkeypatch.setattr(providers, "load_gemini_settings", lambda: ("key", "gemini-2.5-flash", "env", 5.0))
    monkeypatch.setattr(providers, "get_today_usage", lambda: (5.4321, 9))
    sql("""UPDATE core_modules SET enabled = TRUE, features = features || '{"public_front_page": true}'::jsonb WHERE module_id = 'ai_assistant'""")
    res = command(anon_client, "/api/ai/public/command/stream", json={"prompt": "When is trash day?"})
    assert res.status_code == 429
    assert "not available right now" in res.text and "$" not in res.text
