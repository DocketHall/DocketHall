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

"""Nobody can comment on the blog under the name or title of a city official."""

import pytest

from tests.support.payments import ok, sql
from tests.support.website import limit_visitors


@pytest.fixture()
def post(admin_client):
    category = ok(admin_client.post("/api/blog/categories", json={"name": "News", "comment_policy": "open"}), 201)["id"]
    number = ok(admin_client.post("/api/blog/posts", json={
        "category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    return f"/api/blog/public/posts/{number}/comments"


def comment(client, post, name):
    return client.post(post, json={"author_name": name, "body": "Good news"})


@pytest.mark.parametrize("name", ["Mayor Smith", "City of Oakridge", "Planning Department", "Dana Reyes", "reyes, dana", "Sam@example.com", "x" * 81])
def test_a_name_that_misleads_is_refused(admin_client, anon_client, applicant_client, post, name):
    sql("INSERT INTO city_directory_entries (name, title_role, is_elected) VALUES ('Dana Reyes', 'Council Member', TRUE)")
    for client in (anon_client, applicant_client):
        res = comment(client, post, name)
        assert res.status_code == 400
        assert res.json()["detail"][0]["loc"] == ["body", "author_name"]
    assert sql("SELECT count(*) FROM blog_comments") == (0,)


def test_residents_and_staff_comment_under_their_own_names(admin_client, anon_client, post):
    assert [comment(anon_client, post, name).status_code for name in ("Sam", "Ana-María O'Neil Jr.")] == [201, 201]
    assert ok(comment(admin_client, post, "admin"), 201)["author_name"] == "admin"


def test_refused_names_count_towards_the_hourly_limit(admin_client, anon_client, post, monkeypatch):
    """Otherwise anyone could try name after name to learn who has an account."""
    limit_visitors(monkeypatch)
    monkeypatch.setattr("app.modules.communications.blog.public._MAX_COMMENTS_PER_VISITOR_AN_HOUR", 2)
    assert [comment(anon_client, post, "admin").status_code for _ in range(3)] == [400, 400, 429]
