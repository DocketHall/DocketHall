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

"""Council submissions."""

from __future__ import annotations

import sys
import unittest

import pytest

from tests.support.agendas import make_agenda
from tests.support.complaints import staff
from tests.support.paths import REPO
from tests.support.payments import ok, sql

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


class CouncilSubmissionsTests(unittest.TestCase):
    def test_list_council_submissions_scopes_council_member_to_own_rows(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.ai_assistant.executor import run_table_tool

        class _FakeResult:
            def fetchall(self):
                return []

        class _FakeConn:
            def __init__(self):
                self.calls = []

            def execute(self, q, params=()):
                self.calls.append((q.as_string(None) if hasattr(q, "as_string") else str(q), params))
                return _FakeResult()

        conn = _FakeConn()
        council_user = {"id": 42, "role": "council_member", "permissions": ["agendas.submit"]}
        res, _ = run_table_tool(conn, "list_council_submissions", {"status": "pending"}, council_user, "council1")
        self.assertTrue(res["ok"])
        self.assertEqual(len(conn.calls), 1)
        q_str, params = conn.calls[0]
        self.assertIn("submitted_by = %s", q_str)
        self.assertIn(42, params)

        conn_mgr = _FakeConn()
        mgr_user = {"id": 1, "role": "admin", "permissions": ["agendas.manage"]}
        res2, _ = run_table_tool(conn_mgr, "list_council_submissions", {}, mgr_user, "admin")
        self.assertTrue(res2["ok"])
        q_str2, params2 = conn_mgr.calls[0]
        self.assertNotIn("submitted_by = %s", q_str2)
        self.assertNotIn(1, params2)


URL = "/api/agendas/council/submissions"


@pytest.fixture()
def member(api_app):
    return staff(api_app, "agendas.submit", role="council_member")


def propose(client, title="Crosswalk", **fields):
    return ok(client.post(URL, json={"title": title, **fields}), 201)["id"]


def saved(sub_id, column):
    return sql(f"SELECT {column} FROM council_submissions WHERE id = %s", sub_id)[0]


def test_a_page_of_proposals_holds_as_many_as_asked_for(admin_client, member):
    propose(member)
    propose(member, "Bench")
    for reader in (member, admin_client):
        page = reader.get(URL, params={"limit": 2})
        assert (len(ok(page)), page.headers["x-has-more"]) == (2, "false")


def test_a_proposal_cannot_have_a_blank_title(member):
    assert member.post(URL, json={"title": "   "}).status_code == 422
    sub = propose(member)
    assert member.patch(f"{URL}/{sub}", json={"title": "   "}).status_code == 422
    ok(member.patch(f"{URL}/{sub}", json={"title": None}))
    assert saved(sub, "title") == "Crosswalk"


def test_a_proposals_meeting_can_be_taken_off(admin_client, member):
    sub = propose(member, target_agenda_id=make_agenda(admin_client)["id"])
    ok(member.patch(f"{URL}/{sub}", json={"target_agenda_id": None}))
    assert saved(sub, "target_agenda_id") is None


def test_a_member_cannot_delete_another_members_proposal(api_app, member):
    propose(member)
    other = staff(api_app, "agendas.submit", role="council_member")
    theirs = propose(other, "Bench")
    assert member.delete(f"{URL}/{theirs}").status_code == 403
    assert saved(theirs, "title") == "Bench"


def test_a_member_without_an_email_address_gets_nobody_elses_receipt(member, monkeypatch):
    me = ok(member.get("/api/me"))["id"]
    sql("UPDATE users SET email = 'person' || id || '@example.com' WHERE id <> %s", me)
    sql("UPDATE users SET email = '' WHERE id = %s", me)
    sent = []
    monkeypatch.setattr("app.modules.agendas.council_submissions.send_direct_email", lambda to, *_, **__: sent.append(to))
    propose(member)
    assert sent == []


def test_a_requested_meeting_date_cannot_be_in_the_past(admin_client):
    url = "/api/agendas/council/submissions"
    res = admin_client.post(url, json={"title": "Crosswalk", "target_date": "2020-01-01"})
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (400, ["body", "target_date"])
    made = admin_client.post(url, json={"title": "Crosswalk", "target_date": "2090-01-01"})
    assert made.status_code == 201, made.text
    one = f"{url}/{made.json()['id']}"
    assert admin_client.patch(one, json={"target_date": "2020-01-01"}).status_code == 400
    # One that has passed while the proposal waited does not stop other changes.
    sql("UPDATE council_submissions SET target_date = '2020-01-01' WHERE id = %s", made.json()["id"])
    assert admin_client.patch(one, json={"title": "Crosswalk at Elm", "target_date": "2020-01-01"}).status_code == 200
