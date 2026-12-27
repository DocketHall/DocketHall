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

"""Words searched for in website content, as the assistant does. Drafts are only for those who manage the content."""

from datetime import date, timedelta

import pytest

from app.modules.communications.directory import queries as directory_queries
from app.modules.communications.forms import queries as form_queries
from app.modules.communications.pages import queries as page_queries
from app.modules.communications.blog import queries as blog_queries
from app.db import pool
from app.modules.communications.notices import queries as notice_queries
from tests.support.payments import ok, uid
from tests.support.questions import agree

TODAY = date.today()


@pytest.fixture
def word():
    return f"zebra{uid()}"


def _found(search, /, *args, **options):
    with pool.connection() as conn:
        return search(conn, *args, **options)


def _titles(rows, column="title"):
    return [r[column] for r in rows]


def _add(admin, path, *bodies):
    for body in bodies:
        ok(agree(admin, "POST", f"/api/{path}", json=body), 201)


def test_notices(admin_client, word):
    past = (TODAY - timedelta(days=3)).isoformat()
    _add(
        admin_client, "notices",
        {"title": "Out", "summary": word}, {"title": "Draft", "summary": word, "is_published": False},
        {"title": "Over", "summary": word, "expires_at": past, "publish_at": f"{past}T12:00:00Z"}, {"title": "In the text", "body": word}, {"title": "Other"},
    )
    latest, mentioning = notice_queries.latest_notices, notice_queries.notices_mentioning
    assert _titles(_found(latest, public_only=True, search=word, limit=9)) == ["Out"]
    assert _titles(_found(latest, public_only=False, search=word, limit=9)) == ["Over", "Draft", "Out"]
    assert _titles(_found(latest, public_only=False, search=word, limit=2)) == ["Over", "Draft"]
    assert _titles(_found(latest, public_only=False, published=False, search=word, limit=9)) == ["Draft"]
    assert _titles(_found(latest, public_only=False, published=True, search=word, limit=9)) == ["Over", "Out"]
    assert _titles(_found(mentioning, ["nothing-has-this", word], public_only=True, limit=9)) == ["In the text", "Out"]
    assert _titles(_found(mentioning, [word], public_only=False, limit=9)) == ["In the text", "Over", "Draft", "Out"]


def test_blog_posts(admin_client, word):
    shown = ok(admin_client.post("/api/blog/categories", json={"name": f"Shown {word}"}), 201)["id"]
    hidden = ok(admin_client.post("/api/blog/categories", json={"name": f"Hidden {word}", "is_public": False}), 201)["id"]
    _add(
        admin_client, "blog/posts",
        {"category_id": shown, "title": "Out", "lead_in": word, "is_published": True},
        {"category_id": shown, "title": "Draft", "lead_in": word, "is_published": False},
        {"category_id": hidden, "title": "Hidden", "lead_in": word, "is_published": True},
        {"category_id": shown, "title": "In the text", "body": word, "is_published": True},
    )
    latest, mentioning = blog_queries.latest_posts, blog_queries.posts_mentioning
    assert _titles(_found(latest, public_only=True, search=word, limit=9)) == ["Out"]
    assert _titles(_found(latest, public_only=False, search=word, limit=9)) == ["Hidden", "Draft", "Out"]
    assert _titles(_found(latest, public_only=False, published=False, search=word, limit=9)) == ["Draft"]
    assert _titles(_found(mentioning, ["nothing-has-this", word], public_only=True, limit=9)) == ["In the text", "Out"]
    assert _titles(_found(mentioning, [word], public_only=False, limit=9)) == ["In the text", "Hidden", "Draft", "Out"]


def test_pages(admin_client, word):
    _add(
        admin_client, "pages",
        {"title": "Out", "summary": word, "body": "Text", "sort_order": 2, "is_public": True},
        {"title": "Draft", "summary": word, "sort_order": 1, "is_public": False},
        {"title": "In the text", "body": word, "sort_order": 3, "is_public": True},
    )
    latest, mentioning = page_queries.latest_pages, page_queries.pages_mentioning
    assert _titles(_found(latest, public_only=True, search=word, limit=9)) == ["Out"]
    assert _titles(_found(latest, public_only=False, search=word, limit=9)) == ["Draft", "Out"]
    assert _titles(_found(mentioning, ["nothing-has-this", word], public_only=True, limit=9)) == ["Out", "In the text"]
    assert _titles(_found(mentioning, [word], public_only=False, limit=9)) == ["Draft", "Out", "In the text"]


def test_contacts_and_faqs(admin_client, word):
    _add(
        admin_client, "directory/contacts",
        {"name": "Clerk", "department": word, "is_public": True}, {"name": "Private", "department": word, "is_public": False},
        {"name": "Mayor", "title_role": word, "is_elected": True, "is_public": True},
    )
    _add(
        admin_client, "directory/faqs",
        {"question": "Where?", "answer": word, "is_public": True}, {"question": "Who?", "answer": word, "is_public": False},
    )
    contacts, faqs = directory_queries.find_contacts, directory_queries.faqs_mentioning
    assert _titles(_found(contacts, word, public_only=True, limit=9), "name") == ["Mayor", "Clerk"]
    assert _titles(_found(contacts, word, public_only=False, limit=9), "name") == ["Mayor", "Clerk", "Private"]
    assert _titles(_found(faqs, [word], public_only=True, limit=9), "question") == ["Where?"]
    assert _titles(_found(faqs, [word], public_only=False, limit=9), "question") == ["Where?", "Who?"]
    assert {"Where?", "Who?"} <= set(_titles(_found(faqs, [""], public_only=False, limit=99), "question"))


def test_forms(admin_client, word):
    past = (TODAY - timedelta(days=3)).isoformat()
    question = [{"key": "a", "label": "A", "type": "text"}]
    _add(
        admin_client, "forms",
        {"title": "Out", "description": word, "fields": question, "is_public": True},
        {"title": "Draft", "description": word, "fields": question, "is_public": False},
        {"title": "Over", "description": word, "fields": question, "is_public": True, "closes_at": past},
    )
    assert _titles(_found(form_queries.find_forms, word, open_on=TODAY, limit=9)) == ["Out"]
    assert _titles(_found(form_queries.find_forms, word, open_on=None, limit=9)) == ["Out", "Draft", "Over"]
