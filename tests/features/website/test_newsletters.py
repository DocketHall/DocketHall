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

"""Coverage for Newsletters & Groups audience filtering, deduplication, and digest lifecycle."""

from __future__ import annotations

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import outgoing_mail, subscribe

BASE = "/api/communications/newsletters"


@pytest.fixture()
def newsletters_on(monkeypatch):
    monkeypatch.setattr("app.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: True)


@pytest.fixture()
def sent(monkeypatch):
    return outgoing_mail(monkeypatch)


def _seed_groups():
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    sql(
        "INSERT INTO users (username, email, password_hash, role, is_active) VALUES "
        "('clerk_active', 'clerk@example.com', 'x', 'non_admin_staff', TRUE), "
        "('clerk_off', 'off@example.com', 'x', 'non_admin_staff', FALSE), "
        "('no_email', '', 'x', 'non_admin_staff', TRUE)"
    )
    sql(
        "INSERT INTO city_board_members (board_name, seat_name, member_name, email, is_vacant) VALUES "
        "('Planning', 'Chair', 'Alice', 'alice@example.com', FALSE), "
        "('Planning', 'Seat 2', '', 'vacant@example.com', TRUE), "
        "('Planning', 'Seat 3', 'Bob', '', FALSE), "
        "('Zoning', 'Chair', 'Zoe', 'zoe@example.com', FALSE)"
    )
    sql(
        "INSERT INTO city_directory_entries (name, title_role, department, email) VALUES "
        "('Sam', 'Clerk', 'Finance', 'sam@example.com'), "
        "('EmptyDept', 'Helper', '', 'emptydept@example.com'), "
        "('NoMailDept', 'Tech', 'Finance', ''), "
        "('Pat', 'Lead', 'Parks', 'pat@example.com')"
    )
    subscribe("notices", "active-notice@example.com")
    subscribe("blog", "active-blog@example.com")
    sql(
        "INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES "
        "('inactive-notice@example.com', 'notices', 'tok-inactive', FALSE), "
        "('unsub-blog@example.com', 'blog', 'tok-unsub', FALSE)"
    )


def test_audiences_exclude_inactive_vacant_blank_and_disabled_modules(admin_client, newsletters_on, monkeypatch):
    from app.modules.communications.newsletters import audiences as aud

    _seed_groups()
    monkeypatch.setattr(aud, "get_enabled_module_ids", lambda: ["communications"])
    data = ok(admin_client.get(f"{BASE}/audiences"))

    lists = {item["id"]: item["count"] for item in data["lists"]}
    groups = {item["id"]: item["count"] for item in data["groups"]}

    assert lists["all"] == 2
    assert lists["notices"] == 1
    assert lists["blog"] == 1
    assert "agendas" not in lists  # disabled module hidden

    assert groups["users"] == 2  # admin + clerk_active (excludes off + blank)
    assert groups["role:non_admin_staff"] == 1  # clerk_active only
    assert groups["board:Planning"] == 1  # alice only (excludes vacant + blank)
    assert groups["board:Zoning"] == 1
    assert groups["dept:Finance"] == 1  # sam only (excludes blank email)
    assert "dept:" not in groups  # blank department excluded


def test_send_filters_each_audience_and_preserves_unsubscribe_token(admin_client, newsletters_on, sent):
    _seed_groups()
    # Same email in both a mailing list and a DocketHall group
    subscribe("notices", "clerk@example.com")

    # Group listed before list: deduplication must still keep the list unsubscribe token
    res = ok(agree(
        admin_client,
        "POST",
        f"{BASE}/send",
        json={"audiences": ["role:non_admin_staff", "notices"], "subject": "Hello", "body": "Body"},
    ))
    assert res["recipient_count"] == 2
    by_to = {m["to"][0]: m for m in sent}
    assert set(by_to) == {"clerk@example.com", "active-notice@example.com"}
    assert "Unsubscribe" in by_to["clerk@example.com"]["body"]

    sent.clear()
    res = ok(agree(
        admin_client,
        "POST",
        f"{BASE}/send",
        json={"audiences": ["board:Planning"], "subject": "Plan", "body": "Hi"},
    ))
    assert [m["to"] for m in sent] == [["alice@example.com"]]
    assert res["recipient_count"] == 1

    sent.clear()
    ok(agree(
        admin_client,
        "POST",
        f"{BASE}/send",
        json={"audiences": ["dept:Finance"], "subject": "Fin", "body": "Hi"},
    ))
    assert [m["to"] for m in sent] == [["sam@example.com"]]

    sent.clear()
    ok(agree(
        admin_client,
        "POST",
        f"{BASE}/send",
        json={"audiences": ["all"], "subject": "All", "body": "Hi"},
    ))
    assert {m["to"][0] for m in sent} == {"active-notice@example.com", "active-blog@example.com", "clerk@example.com"}

    sent.clear()
    ok(agree(
        admin_client,
        "POST",
        f"{BASE}/send",
        json={"audiences": ["users"], "subject": "Users", "body": "Hi"},
    ))
    assert {m["to"][0] for m in sent} == {"admin@example.com", "clerk@example.com"}


def test_send_rejects_empty_audiences_empty_recipients_and_missing_smtp(admin_client, newsletters_on, sent, monkeypatch):
    from app import mail_server

    assert admin_client.post(f"{BASE}/send", json={"audiences": ["  "], "subject": "S", "body": "B"}).status_code == 400
    assert admin_client.post(f"{BASE}/send", json={"audiences": ["board:Missing"], "subject": "S", "body": "B"}).status_code == 400

    monkeypatch.setattr(mail_server, "get_smtp_config", lambda _conn: None)
    assert admin_client.post(f"{BASE}/send", json={"audiences": ["all"], "subject": "S", "body": "B"}).status_code == 400
    assert not sent


def test_digest_lifecycle_validation_isolation_and_freeze(admin_client, newsletters_on, sent, monkeypatch):
    from app import mail_server

    _seed_groups()
    bad_dates = admin_client.post(
        f"{BASE}/digests/build",
        json={"window_start": "2026-12-20", "window_end": "2026-12-19"},
    )
    assert bad_dates.status_code == 400

    d1 = ok(admin_client.post(
        f"{BASE}/digests/build",
        json={"window_start": "2026-12-01", "window_end": "2026-12-07", "topic": "notices", "subject": "First", "subtitle": "Sub1"},
    ))
    d2 = ok(admin_client.post(
        f"{BASE}/digests/build",
        json={"window_start": "2026-12-08", "window_end": "2026-12-14", "topic": "blog", "subject": "Second", "subtitle": "Sub2"},
    ))

    # Partial update modifies only d1's subject and leaves d2 untouched
    updated = ok(admin_client.put(f"{BASE}/digests/{d1['id']}", json={"subject": "First Edited"}))
    assert updated["subject"] == "First Edited"
    assert updated["subtitle"] == "Sub1"
    assert updated["topic"] == "notices"
    digests = {d["id"]: d for d in ok(admin_client.get(f"{BASE}/digests"))["digests"]}
    assert digests[d2["id"]]["subject"] == "Second"

    # Missing SMTP refuses send
    monkeypatch.setattr(mail_server, "get_smtp_config", lambda _conn: None)
    assert agree(admin_client, "POST", f"{BASE}/digests/{d1['id']}/send").status_code == 400

    # Missing admin email refuses test preview
    sql("UPDATE users SET email = '' WHERE username = 'admin'")
    assert admin_client.post(f"{BASE}/digests/{d1['id']}/test").status_code == 400

    # Send d1 with SMTP restored; d2 remains draft and d1 is frozen
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    outgoing_mail(monkeypatch)
    res = ok(agree(admin_client, "POST", f"{BASE}/digests/{d1['id']}/send"))
    assert res["recipient_count"] == 1
    assert admin_client.put(f"{BASE}/digests/{d1['id']}", json={"subject": "Nope"}).status_code == 400
    assert agree(admin_client, "POST", f"{BASE}/digests/{d1['id']}/send").status_code == 400
    digests = {d["id"]: d for d in ok(admin_client.get(f"{BASE}/digests"))["digests"]}
    assert digests[d1["id"]]["status"] == "sent"
    assert digests[d2["id"]]["status"] == "draft"


def test_subscription_user_count_and_bulletin_skip_inactive_and_blank(admin_client, sent):
    _seed_groups()
    sub_list = ok(admin_client.get("/api/subscriptions"))
    assert sub_list["user_count"] == 2  # admin + clerk_active only

    ok(agree(admin_client, "POST", "/api/subscriptions/bulletin", json={"topic": "all", "subject": "Hi", "body": "All"}))
    assert {m["to"][0] for m in sent} == {"active-notice@example.com", "active-blog@example.com"}

    sent.clear()
    ok(agree(admin_client, "POST", "/api/subscriptions/bulletin", json={"topic": "notices", "subject": "Hi", "body": "One"}))
    assert [m["to"] for m in sent] == [["active-notice@example.com"]]
