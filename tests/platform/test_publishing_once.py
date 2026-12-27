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

"""Something public is announced once: the first time (`app/announcements.py`). Publishing it again emails nobody."""

import pytest

from tests.support.agendas import make_agenda
from tests.support.mail import collect, to
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree, question
from tests.support.website import subscribe


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def _notice(admin):
    made = ok(admin.post("/api/notices", json={"title": "Water off", "is_published": False, "notify_subscribers": True}), 201)
    return f"/api/notices/{made['id']}", {"is_published": True}, {"is_published": False}


def _post(admin):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)["id"]
    made = ok(admin.post("/api/blog/posts", json={"category_id": category, "title": "Parade", "is_published": False}), 201)
    return f"/api/blog/posts/{made['id']}", {"is_published": True, "notify_subscribers": True}, {"is_published": False}


def _record(admin):
    made = ok(admin.post("/api/records", json={"title": "Budget", "is_public": False}), 201)
    return f"/api/records/{made['id']}", {"is_public": True}, {"is_public": False}


def _agenda(admin):
    return f"/api/agendas/{make_agenda(admin)['id']}", {"status": "Finalized Agendas"}, {"status": "In-Progress Agendas"}


def test_the_button_does_not_promise_an_email_that_nobody_gets(admin_client, sent):
    sql("DELETE FROM public_subscriptions")
    url, publish, _ = _notice(admin_client)
    asked = question(admin_client.patch(url, json=publish))
    assert asked["button"] == "Publish" and asked["because"][-1].startswith("This emails nobody now")


@pytest.mark.parametrize(("topic", "draft"), [("notices", _notice), ("blog", _post), ("records", _record), ("agendas", _agenda)])
def test_publishing_again_emails_nobody(admin_client, sent, topic, draft):
    reader = subscribe(topic)
    url, publish, hide = draft(admin_client)
    first = question(admin_client.patch(url, json=publish))
    assert first["because"][-1].startswith("This emails 1 person signed up for ")
    assert first["button"].endswith(" and Email") and to(sent, reader) == []
    ok(agree(admin_client, "PATCH", url, json=publish))
    assert len(to(sent, reader)) == 1
    ok(agree(admin_client, "PATCH", url, json=hide))
    sent.clear()  # an agenda that is taken back tells its readers
    again = question(admin_client.patch(url, json=publish))
    assert again["because"][-1] == "It was published before, so subscribers are not emailed."
    assert not again["button"].endswith("Email")
    ok(agree(admin_client, "PATCH", url, json=publish))
    assert to(sent, reader) == []


def test_what_first_went_out_quietly_is_not_emailed_later(admin_client, sent):
    reader = subscribe("notices")
    url, publish, hide = _notice(admin_client)
    ok(admin_client.patch(url, json={"notify_subscribers": False}))
    quiet = question(admin_client.patch(url, json=publish))
    assert quiet["because"] == ["Anyone can then read it on the city's website.", "Subscribers are not emailed."] and quiet["button"] == "Publish"
    ok(agree(admin_client, "PATCH", url, json=publish))
    ok(admin_client.patch(url, json={**hide, "notify_subscribers": True}))
    ok(agree(admin_client, "PATCH", url, json=publish))
    assert to(sent, reader) == []


def test_the_question_says_when_a_scheduled_notice_goes_out(admin_client, sent):
    subscribe("notices")
    subscribe("notices")
    url, _, _ = _notice(admin_client)
    asked = question(admin_client.patch(url, json={"publish_at": "2090-01-01T18:00:00Z"}))
    assert asked["title"] == 'Schedule "Water off"?' and asked["button"] == "Schedule and Email"
    assert "2090" in asked["because"][0] and "This emails 2 people" in asked["because"][1]


def test_nobody_signed_up_is_said_too(admin_client, sent):
    url, publish, _ = _notice(admin_client)
    assert question(admin_client.patch(url, json=publish))["because"][-1].startswith("This emails nobody now:")


def test_what_was_public_before_the_upgrade_counts_as_announced(api_client):
    from app.db import pool
    from app.migrations import MIGRATIONS

    public, draft = (
        sql("INSERT INTO city_notices (title, category, is_published) VALUES ('Water off', 'news', %s) RETURNING id", shown)[0] for shown in (True, False)
    )
    category = sql("INSERT INTO blog_categories (slug, name) VALUES (%s, 'News') RETURNING id", uid())[0]
    out, waiting = (
        sql("INSERT INTO blog_posts (category_id, slug, title, is_published, pending_announcement) VALUES (%s, %s, 'Parade', TRUE, %s) RETURNING id",
            category, uid(), pending)[0] for pending in ("", "subscribers")
    )
    with pool.connection() as conn:
        next(m for m in MIGRATIONS if m.name == "note_what_is_public_already").apply(conn)
        noted = {tuple(r) for r in conn.execute("SELECT topic, item_id FROM first_publications").fetchall()}
    assert {("notices", public), ("blog", out)} <= noted
    assert not {("notices", draft), ("blog", waiting)} & noted


def test_a_notice_published_now_is_public_now_whatever_date_it_waited_for(admin_client, anon_client, sent):
    reader = subscribe("notices")
    url, publish, hide = _notice(admin_client)
    ok(agree(admin_client, "PATCH", url, json={"publish_at": "2090-01-01T18:00:00Z"}))
    assert to(sent, reader) == []
    shown = ok(agree(admin_client, "PATCH", url, json=publish))
    assert (shown["is_published"], shown["publish_at"][:4] < "2090") == (True, True)
    listed = [n["id"] for n in ok(anon_client.get("/api/notices/public"))]
    assert listed == [shown["id"]] and len(to(sent, reader)) == 1
    # Hidden and shown again, it keeps the day it came out.
    ok(admin_client.patch(url, json=hide))
    assert ok(agree(admin_client, "PATCH", url, json=publish))["publish_at"] == shown["publish_at"]


def test_a_notice_published_with_a_later_date_waits_for_it(admin_client, anon_client, sent):
    subscribe("notices")
    later = {"is_published": True, "publish_at": "2090-01-01T18:00:00Z"}
    new = {"title": "Water off", "notify_subscribers": True, **later}
    assert question(admin_client.post("/api/notices", json=new))["button"] == "Schedule and Email"
    made = ok(agree(admin_client, "POST", "/api/notices", json=new), 201)
    url, publish, _ = _notice(admin_client)
    changed = ok(agree(admin_client, "PATCH", url, json=later))
    # Out already, a later date hides it until then.
    out, _, _ = _notice(admin_client)
    ok(agree(admin_client, "PATCH", out, json=publish))
    sent.clear()
    moved = ok(admin_client.patch(out, json={"publish_at": later["publish_at"]}))
    for notice in (made, changed, moved):
        assert (notice["is_published"], notice["publish_at"][:4]) == (False, "2090")
    assert ok(anon_client.get("/api/notices/public")) == [] and sent == []


def test_nobody_is_emailed_about_a_notice_that_residents_cannot_read(admin_client, sent):
    from app.db import pool
    from app.modules.communications.notices import publishing, queries

    subscribe("notices")
    ids = [sql("INSERT INTO city_notices (title, category, is_published, publish_at, notify_subscribers) "
               "VALUES ('Water off', 'news', %s, %s, TRUE) RETURNING id", shown, day)[0]
           for shown, day in ((True, "2090-01-01"), (False, "2020-01-01"), (True, "2020-01-01"))]
    with pool.connection() as conn:
        for notice in ids:
            row = queries.update_notice(conn, notice, {"summary": "Main Street"})
            publishing.announce(conn, row, "A new", actor="")
        noted = [r["item_id"] for r in conn.execute("SELECT item_id FROM first_publications WHERE topic = 'notices'").fetchall()]
    assert noted == ids[2:]


def test_each_kind_of_text_is_announced_by_itself(admin_client, sent):
    """A notice and an article may have the same number, and only one of them was public."""
    subscribe("notices")
    url, publish, _ = _notice(admin_client)
    number = int(url.rsplit("/", 1)[1])
    sql("INSERT INTO first_publications (topic, item_id) VALUES ('blog', %s)", number)
    assert question(admin_client.patch(url, json=publish))["button"] == "Publish and Email"
