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

"""Comments and form answers from the public: how many are kept, and how often staff are emailed about them."""

import time
from types import SimpleNamespace

import pytest

from tests.support.payments import ok, sql, uid
from tests.support.website import at_the_same_moment, from_address, limit_visitors


class Comments:
    table, module, cap = "blog_posts", "app.modules.communications.blog.public", "_MAX_COMMENTS_PER_POST"
    told = "_BLOG_COMMENT_NOTIFY_LAST"
    hourly, rows, set_aside = "_MAX_COMMENTS_PER_VISITOR_AN_HOUR", "blog_comments", "rejected"

    @staticmethod
    def make(admin):
        category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]
        return ok(admin.post("/api/blog/posts", json={
            "category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]

    @staticmethod
    def send(client, item):
        return client.post(f"/api/blog/public/posts/{item}/comments", json={"author_name": "Sam", "body": "Good news"})


class Answers:
    table, module, cap = "city_forms", "app.modules.communications.forms.answering", "_MAX_SUBMISSIONS_PER_FORM"
    told = "_FORM_NOTIFY_LAST"
    hourly, rows, set_aside = "_MAX_ANSWERS_PER_VISITOR_AN_HOUR", "city_form_submissions", "archived"

    @staticmethod
    def make(admin):
        return ok(admin.post("/api/forms", json={"title": "Survey", "fields": [{"key": "note", "label": "Note"}]}), 201)["id"]

    @staticmethod
    def send(client, item):
        return client.post(f"/api/forms/public/{item}/submit", json={"responses": {"note": "Hi"}})


@pytest.fixture(params=[Comments, Answers])
def kind(request, monkeypatch):
    monkeypatch.setattr(f"{request.param.module}.{request.param.cap}", 2)
    return request.param


def test_a_full_post_or_form_takes_no_more(kind, admin_client, anon_client):
    item, other = kind.make(admin_client), kind.make(admin_client)
    assert [kind.send(anon_client, item).status_code for _ in range(3)] == [201, 201, 429]
    assert kind.send(anon_client, other).status_code == 201


def test_staff_make_room_by_setting_entries_aside(kind, admin_client, anon_client):
    item = kind.make(admin_client)
    assert [kind.send(anon_client, item).status_code for _ in range(3)] == [201, 201, 429]
    sql(f"UPDATE {kind.rows} SET status = %s", kind.set_aside)
    assert kind.send(anon_client, item).status_code == 201


def test_one_visitor_cannot_fill_a_post_or_form(kind, admin_client, anon_client, monkeypatch):
    limit_visitors(monkeypatch)
    monkeypatch.setattr(f"{kind.module}.{kind.cap}", 100)
    monkeypatch.setattr(f"{kind.module}.{kind.hourly}", 3)
    item, other = kind.make(admin_client), kind.make(admin_client)
    assert [kind.send(anon_client, item).status_code for _ in range(4)] == [201, 201, 201, 429]
    assert kind.send(anon_client, other).status_code == 201


def test_a_full_post_or_form_still_takes_a_few_from_each_visitor(kind, admin_client, anon_client, monkeypatch):
    limit_visitors(monkeypatch)
    item = kind.make(admin_client)
    from_address(monkeypatch, "198.51.100.7")
    assert [kind.send(anon_client, item).status_code for _ in range(8)] == [201] * 7 + [429]
    from_address(monkeypatch, "198.51.100.8")
    assert kind.send(anon_client, item).status_code == 201


def test_the_last_place_goes_to_one_of_two_simultaneous_senders(kind, admin_client, anon_client):
    item = kind.make(admin_client)
    kind.send(anon_client, item)
    hold = (f"SELECT 1 FROM {kind.table} WHERE id = %s FOR UPDATE", (item,))
    answers = at_the_same_moment(hold, *[lambda: kind.send(anon_client, item)] * 2)
    assert sorted(r.status_code for r in answers) == [201, 429]


def test_staff_get_one_email_for_a_burst(kind, admin_client, anon_client, monkeypatch):
    sent = []
    monkeypatch.setattr(f"{kind.module}.{kind.told}", {})  # an earlier test may have used the same number
    just_started = SimpleNamespace(**{**vars(time), "monotonic": lambda: 5.0})
    monkeypatch.setattr(f"{kind.module}.time", just_started)  # the first email must not wait then either
    monkeypatch.setattr(f"{kind.module}.send_notification_email", lambda *a, **kw: sent.append(a))
    item, other = kind.make(admin_client), kind.make(admin_client)
    for _ in range(2):
        assert kind.send(anon_client, item).status_code == 201
    assert len(sent) == 1
    kind.send(anon_client, other)
    assert len(sent) == 2
