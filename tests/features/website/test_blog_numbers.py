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
"""The number beside a blog category or a comment status is of what choosing it lists."""

import pytest

from tests.support.assistant import sql
from tests.support.payments import ok

pytestmark = pytest.mark.usefixtures("admin_client")

POST = (
    "INSERT INTO blog_posts (category_id, slug, title, tags, is_published, publish_at, expires_at) "
    "VALUES (%s, %s, %s, %s::jsonb, %s, now() + %s::interval, current_date + %s::int) RETURNING id"
)


@pytest.fixture
def news():
    news, parks = (
        sql("INSERT INTO blog_categories (name, slug, is_public) VALUES (%s, %s, TRUE) RETURNING id", name, name.lower())[0][0]
        for name in ("Newsroom", "Parks")
    )
    for category, slug, tags, published, starts, ends in (
        (news, "up", '["snow"]', True, "-1 day", None),
        (news, "draft", "[]", False, "-1 day", None),
        (news, "next-week", '["snow"]', True, "7 days", None),
        (news, "last-week", '["snow"]', True, "-9 days", -7),
        (parks, "trail", "[]", True, "-1 day", 7),
        (parks, "trail-map", '["snow"]', True, "-1 day", None),
    ):
        sql(POST, category, slug, slug, tags, published, starts, ends)
    return news


def numbers(client, address):
    answer = ok(client.get(address))
    categories = answer["categories"] if isinstance(answer, dict) else answer
    return {c["slug"]: c["published_count"] for c in categories if c["slug"] in ("newsroom", "parks")}


def test_staff_are_told_how_many_posts_are_up_now(admin_client, news):
    assert numbers(admin_client, "/api/blog/categories") == {"newsroom": 1, "parks": 2}


@pytest.mark.parametrize(("filters", "expected"), [
    ("", {"newsroom": 1, "parks": 2}),
    ("&tag=Snow", {"newsroom": 1, "parks": 1}),
    ("&q=trail", {"newsroom": 0, "parks": 2}),
    ("&q=trail&tag=snow", {"newsroom": 0, "parks": 1}),
])
def test_the_public_numbers_match_the_list_with_a_search_and_a_tag(anon_client, news, filters, expected):
    assert numbers(anon_client, f"/api/blog/public?limit=50{filters}") == expected
    for slug, number in expected.items():
        chosen = f"/api/blog/public?category={slug}{filters}"
        assert len(ok(anon_client.get(chosen))["posts"]) == number, slug
        assert numbers(anon_client, chosen) == expected, "choosing one category must not change the numbers of the others"


def test_a_private_category_is_not_named_to_the_public(anon_client, news):
    sql("UPDATE blog_categories SET is_public = FALSE WHERE slug = 'parks'")
    assert numbers(anon_client, "/api/blog/public?limit=50") == {"newsroom": 1}


def test_comments_of_one_post_are_counted_for_that_post(admin_client, news):
    up, trail = (sql("SELECT id FROM blog_posts WHERE slug = %s", slug)[0][0] for slug in ("up", "trail"))
    for post, status in ((up, "pending"), (up, "approved"), (trail, "pending")):
        sql("INSERT INTO blog_comments (post_id, author_name, body, status) VALUES (%s, 'Vi', 'Nice', %s)", post, status)
    assert ok(admin_client.get("/api/blog/comments"))["counts"] == {"pending": 2, "approved": 1, "rejected": 0}
    of_one = ok(admin_client.get(f"/api/blog/comments?status=all&post_id={up}"))
    assert of_one["counts"] == {"pending": 1, "approved": 1, "rejected": 0}
    assert len(of_one["items"]) == 2
