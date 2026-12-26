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

"""Who is emailed when a notice or a blog post is published."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import ok, uid
from tests.support.website import subscribe

NOTICES = "/api/notices"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def notice(admin, **over):
    return ok(admin.post(NOTICES, json={"title": f"Water off {uid()}", "category": "public_notice", **over}), 201)


@pytest.mark.parametrize("choice", [{}, {"notify_subscribers": True}, {"notify_subscribers": False}])
def test_publishing_a_notice(admin_client, anon_client, sent, choice):
    reader = subscribe("notices")
    made = notice(admin_client, **choice)
    wanted = choice.get("notify_subscribers", True)
    assert made["notify_subscribers"] is wanted
    mail = to(sent, reader)
    assert len(mail) == int(wanted)
    if wanted:
        assert f"{SITE}/#notices/{made['id']}" in mail[0]["body"]
    public = next(n for n in ok(anon_client.get(f"{NOTICES}/public")) if n["id"] == made["id"])
    assert "notify_subscribers" not in public


@pytest.mark.parametrize("wanted", [True, False])
def test_the_choice_is_kept_until_a_draft_is_published(admin_client, sent, wanted):
    reader = subscribe("notices")
    made = notice(admin_client, is_published=False)
    ok(admin_client.patch(f"{NOTICES}/{made['id']}", json={"notify_subscribers": wanted}))
    assert to(sent, reader) == []
    ok(admin_client.patch(f"{NOTICES}/{made['id']}", json={"is_published": True}))
    assert len(to(sent, reader)) == int(wanted)
    ok(admin_client.patch(f"{NOTICES}/{made['id']}", json={"summary": "Now with hours"}))
    assert len(to(sent, reader)) == int(wanted)


def post(admin, **over):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)
    return ok(admin.post("/api/blog/posts", json={"category_id": category["id"], "title": f"Parade {uid()}", "body": "Saturday", **over}), 201)


@pytest.mark.parametrize("choice", [{}, {"notify_subscribers": False}])
def test_a_new_blog_post_emails_subscribers_unless_told_not_to(admin_client, sent, choice):
    reader = subscribe("blog")
    post(admin_client, is_published=True, **choice)
    assert len(to(sent, reader)) == int(not choice)


@pytest.mark.parametrize("choice", [{}, {"notify_subscribers": False}])
def test_publishing_a_draft_post(admin_client, sent, choice):
    reader = subscribe("blog")
    made = post(admin_client, is_published=False, **choice)
    ok(admin_client.patch(f"/api/blog/posts/{made['id']}", json={"is_published": True}))
    assert len(to(sent, reader)) == 1  # a draft keeps no choice: publishing it without saying tells subscribers


def test_editing_a_published_post_emails_nobody(admin_client, sent):
    reader = subscribe("blog")
    made = post(admin_client, is_published=True, notify_subscribers=False)
    ok(admin_client.patch(f"/api/blog/posts/{made['id']}", json={"lead_in": "Bring a chair"}))
    assert to(sent, reader) == []
