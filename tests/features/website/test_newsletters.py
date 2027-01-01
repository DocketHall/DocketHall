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

"""Coverage for Newsletters & Groups: audience filtering, deduplication, permissions, and digest lifecycle."""

from __future__ import annotations

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree, question, yes
from tests.support.website import outgoing_mail, staff_client, subscribe

BASE = "/api/communications/newsletters"
SEND = f"{BASE}/send"


@pytest.fixture(autouse=True)
def newsletters_on(monkeypatch):
    monkeypatch.setattr("app.registry.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: True)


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
    from app.messages import mail_server

    assert admin_client.post(f"{BASE}/send", json={"audiences": ["  "], "subject": "S", "body": "B"}).status_code == 400
    assert admin_client.post(f"{BASE}/send", json={"audiences": ["board:Missing"], "subject": "S", "body": "B"}).status_code == 400

    monkeypatch.setattr(mail_server, "get_smtp_config", lambda _conn: None)
    assert admin_client.post(f"{BASE}/send", json={"audiences": ["all"], "subject": "S", "body": "B"}).status_code == 400
    assert not sent


def test_digest_lifecycle_validation_isolation_and_freeze(admin_client, newsletters_on, sent, monkeypatch):
    from app.messages import mail_server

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


def email(*audiences, **over):
    return {"audiences": list(audiences), "subject": "Update", "body": "Hello", **over}


def digest(client, topic, **over):
    return ok(client.post(f"{BASE}/digests/build", json={
        "window_start": "2026-12-20", "window_end": "2026-12-26", "topic": topic, **over}))


def updates(sent):
    return [m for m in sent if "Update" in m["subject"]]


@pytest.mark.parametrize("audience", ["all", "users", "role:admin", "board:Planning Commission", "dept:Public Works"])
def test_only_administrators_email_everyone_and_groups(admin_client, sent, audience):
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    subscribe("notices")
    assert agree(clerk, "POST", SEND, json=email(audience)).status_code == 403
    assert agree(clerk, "POST", SEND, json=email("notices", audience)).status_code == 403
    assert not updates(sent)


def test_staff_email_only_the_lists_of_what_they_manage(admin_client, sent):
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    reader = subscribe("notices")
    subscribe("blog")
    assert agree(clerk, "POST", SEND, json=email("blog")).status_code == 403
    assert agree(clerk, "POST", SEND, json=email("weather")).status_code == 400  # no such list
    assert ok(agree(clerk, "POST", SEND, json=email("notices")))["recipient_count"] == 1
    assert [m["to"] for m in updates(sent)] == [[reader]]


def test_administrators_email_groups(admin_client, sent):
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    ok(agree(admin_client, "POST", SEND, json=email("role:admin")))
    assert ["admin@example.com"] in [m["to"] for m in updates(sent)]


def test_staff_see_only_the_lists_they_may_email(admin_client):
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    theirs = ok(clerk.get(f"{BASE}/audiences"))
    ids = [a["id"] for a in theirs["lists"]]
    assert "notices" in ids and "blog" not in ids and "all" not in ids
    assert theirs["groups"] == []
    every = ok(admin_client.get(f"{BASE}/audiences"))
    assert {"all", "notices", "blog"} <= {a["id"] for a in every["lists"]}
    assert "users" in [g["id"] for g in every["groups"]]


def test_a_digest_to_a_group_is_restricted_to_administrators(admin_client, sent):
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    # Non-admin staff cannot create a draft targeting a group
    assert clerk.post(f"{BASE}/digests/build", json={
        "window_start": "2026-12-20", "window_end": "2026-12-26", "topic": "notices,users",
    }).status_code == 403

    draft = digest(admin_client, "notices,users", subject="Admin Only Draft")
    # Non-admin staff cannot see, edit, test, or send the admin's group draft
    visible_ids = [d["id"] for d in ok(clerk.get(f"{BASE}/digests"))["digests"]]
    assert draft["id"] not in visible_ids
    assert clerk.put(f"{BASE}/digests/{draft['id']}", json={"subject": "Hijacked"}).status_code == 403
    assert clerk.post(f"{BASE}/digests/{draft['id']}/test").status_code == 403
    assert agree(clerk, "POST", f"{BASE}/digests/{draft['id']}/send").status_code == 403
    assert not [m for m in sent if "Admin Only Draft" in m["subject"]]
    assert ok(admin_client.get(f"{BASE}/digests"))["digests"][0]["status"] == "draft"

    # Non-admin staff cannot retarget a list draft to a group either
    own_draft = digest(clerk, "notices", subject="List Only")
    assert clerk.put(f"{BASE}/digests/{own_draft['id']}", json={"topic": "role:admin"}).status_code == 403


def test_digest_archive_rerenders_safely_with_security_headers(admin_client, anon_client, sent):
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    subscribe("notices")
    pub = digest(admin_client, "notices", subject="Weekly Update")
    ok(agree(admin_client, "POST", f"{BASE}/digests/{pub['id']}/send"))
    sql("UPDATE newsletter_issues SET rendered_html = '<script>alert(1)</script>' WHERE id = %s", pub["id"])

    resp = anon_client.get(f"/api/subscriptions/bulletins/{pub['slug']}")
    assert resp.status_code == 200
    assert "<script>" not in resp.text
    assert "Weekly Update" in resp.text
    assert "default-src 'none'" in resp.headers.get("content-security-policy", "")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("vary") == "Host"


def test_bulletin_archive_enforces_visitor_rate_limit(admin_client, anon_client, sent, monkeypatch):
    from app.limits import rate_limit

    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    subscribe("notices")
    pub = digest(admin_client, "notices", subject="Rate Limit Update")
    ok(agree(admin_client, "POST", f"{BASE}/digests/{pub['id']}/send"))

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr("app.limits.public_limits.is_rate_limiting_enabled", lambda: True)
    rate_limit.rate_limiter._hits.clear() if hasattr(rate_limit.rate_limiter, "_hits") else None
    headers = {"X-Forwarded-For": "198.51.100.77"}
    statuses = [anon_client.get(f"/api/subscriptions/bulletins/{pub['slug']}", headers=headers).status_code for _ in range(61)]
    assert statuses[0] == 200
    assert 429 in statuses


def test_subscription_digest_and_import_routes_obey_newsletters_switch(admin_client, monkeypatch):
    monkeypatch.setattr("app.registry.feature_gate.is_feature_enabled", lambda *_args, **_kwargs: False)
    assert admin_client.get(f"{BASE}/digests").status_code == 404
    assert admin_client.post(
        f"{BASE}/import-csv",
        files={"file": ("a.csv", b"Email Address\na@example.com\n", "text/csv")},
        data={"topic": "notices", "dry_run": "true"},
    ).status_code == 404
    # Legacy routes are removed (both match DELETE /api/subscriptions/{sub_id} -> 405 Method Not Allowed).
    assert admin_client.get("/api/subscriptions/digests").status_code == 405
    assert admin_client.post(
        "/api/subscriptions/import-csv",
        files={"file": ("a.csv", b"Email Address\na@example.com\n", "text/csv")},
        data={"topic": "notices", "dry_run": "true"},
    ).status_code == 405


def test_a_digest_for_groups_alone_has_no_public_page(admin_client, anon_client, sent):
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    subscribe("notices")
    unsent = digest(admin_client, "notices", subject="Still a draft")
    sql("UPDATE newsletter_issues SET rendered_html = '<p>draft</p>' WHERE id = %s", unsent["id"])
    assert anon_client.get(f"/api/subscriptions/bulletins/{unsent['slug']}").status_code == 404
    staff_only = digest(admin_client, "role:admin", subject="Staff only")
    public = digest(admin_client, "notices,role:admin", subject="For everyone")
    assert [staff_only["archive_public"], public["archive_public"]] == [False, True]
    for draft in (staff_only, public):
        ok(agree(admin_client, "POST", f"{BASE}/digests/{draft['id']}/send"))
    assert anon_client.get(f"/api/subscriptions/bulletins/{staff_only['slug']}").status_code == 404
    assert "For everyone" in anon_client.get(f"/api/subscriptions/bulletins/{public['slug']}").text
    to_admin = {m["subject"].split("] ")[-1]: m["body"] for m in sent if m["to"] == ["admin@example.com"]}
    assert "View in browser" not in to_admin["Staff only"] and staff_only["slug"] not in to_admin["Staff only"]
    assert f"/api/subscriptions/bulletins/{public['slug']}" in to_admin["For everyone"]


@pytest.mark.parametrize("section", [
    {"kind": "script", "items": []},
    {"kind": "events", "items": [{"title": "Hike", "onclick": "alert(1)"}]},
    {"kind": "meetings", "items": [{"title": "Council", "status": "postponed"}]},
    {"kind": "note", "items": [{"body": "B" * 4001}]},
    {"kind": "note", "items": [{"body": "Hi"}] * 31},
    {"kind": "note", "items": "Hi"},
    {"kind": "note", "heading": "H", "items": [], "style": "color:red"},
])
def test_digest_sections_hold_only_known_kinds_and_fields(admin_client, section):
    draft = digest(admin_client, "notices")
    window = {"window_start": "2026-12-20", "window_end": "2026-12-26", "sections": [section]}
    assert admin_client.put(f"{BASE}/digests/{draft['id']}", json={"sections": [section]}).status_code == 422
    assert admin_client.post(f"{BASE}/digests/build", json=window).status_code == 422
    assert admin_client.post("/api/subscriptions/digests/build", json=window).status_code == 404


def test_digest_sections_are_saved_with_every_field(admin_client):
    draft = digest(admin_client, "notices")
    events = {"kind": "events", "heading": "Events", "items": [{"title": "Hike", "when": "Dec 23"}]}
    saved = ok(admin_client.put(f"{BASE}/digests/{draft['id']}", json={"sections": [events]}))
    hike = {"title": "Hike", "when": "Dec 23", "location": "", "status": "", "body": "", "url": ""}
    assert saved["sections"] == [{**events, "items": [hike]}]


def test_each_person_may_send_five_emails_in_ten_minutes(admin_client, sent, monkeypatch):
    from app.limits import rate_limit

    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    subscribe("notices")
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    draft = digest(admin_client, "notices")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    try:
        assert [agree(admin_client, "POST", SEND, json=email("notices")).status_code for _ in range(6)] == [200] * 5 + [429]
        assert agree(admin_client, "POST", f"{BASE}/digests/{draft['id']}/send").status_code == 429
        assert ok(admin_client.get(f"{BASE}/digests"))["digests"][0]["status"] == "draft"
        assert agree(clerk, "POST", SEND, json=email("notices")).status_code == 200  # counted for each person
        assert [admin_client.post(f"{BASE}/digests/{draft['id']}/test").status_code for _ in range(11)] == [200] * 10 + [429]
    finally:
        rate_limit.rate_limiter.reset()


def test_importing_subscribers_needs_their_agreement_confirmed(admin_client):
    from app.subscriptions.newsletter_digests import IMPORT_CONSENT_NEEDED

    sql("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES ('gone@example.com', 'notices', 'tok-gone', FALSE)")
    csv = b"Email Address,Status\nnew@example.com,subscribed\ngone@example.com,subscribed\n"

    def send(**form):
        return agree(admin_client, "POST", f"{BASE}/import-csv",
                     files={"file": ("audience.csv", csv, "text/csv")}, data={"topic": "notices", **form})

    assert ok(send())["new"] == 1  # a preview needs no confirmation and saves nothing
    refused = send(dry_run="false")
    assert refused.status_code == 400 and refused.json()["detail"] == IMPORT_CONSENT_NEEDED
    assert sql("SELECT count(*) FROM public_subscriptions WHERE email = 'new@example.com'") == (0,)
    ok(send(dry_run="false", consent_confirmed="true"))
    assert sql("SELECT is_active FROM public_subscriptions WHERE email = 'new@example.com'") == (True,)
    assert sql("SELECT is_active FROM public_subscriptions WHERE email = 'gone@example.com'") == (False,)  # stays unsubscribed


def test_an_import_does_not_sign_up_again_someone_who_unsubscribed_long_ago(admin_client, anon_client):
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active, unsubscribed_at, created_at) "
        "VALUES ('gone@example.com', 'notices', 'tok-gone', FALSE, now() - interval '30 days', now() - interval '1 year')")
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active, created_at) "
        "VALUES ('never@example.com', 'notices', 'tok-never', FALSE, now() - interval '30 days')")
    ok(anon_client.post("/api/subscriptions/subscribe", json={"email": "someone@example.com", "topics": ["notices"]}))
    assert sql("SELECT count(*) FROM public_subscriptions WHERE email = 'never@example.com'") == (0,)  # never confirmed
    csv = b"Email Address\ngone@example.com\n"
    imported = ok(agree(admin_client, "POST", f"{BASE}/import-csv", files={"file": ("a.csv", csv, "text/csv")},
                        data={"topic": "notices", "dry_run": "false", "consent_confirmed": "true"}))
    assert imported["new"] == 0
    assert sql("SELECT is_active FROM public_subscriptions WHERE email = 'gone@example.com'") == (False,)


def test_mailchimp_csv_handles_empty_files_alternate_headers_and_missing_email_column(admin_client):
    def upload(raw: bytes):
        return admin_client.post(
            f"{BASE}/import-csv",
            files={"file": ("audience.csv", raw, "text/csv")},
            data={"topic": "notices", "dry_run": "true"},
        )

    empty = ok(upload(b"Email Address,Status\n"))
    assert (empty["valid"], empty["new"], empty["invalid"], empty["skipped_status"]) == (0, 0, 0, 0)

    short_headers = ok(upload(b"Email,Email Status\na@example.com,subscribed\nb@example.com,unsubscribed\n"))
    assert (short_headers["valid"], short_headers["skipped_status"]) == (1, 1)

    status_header = ok(upload(b"Email Address,Status\nc@example.com,subscribed\nd@example.com,unsubscribed\n"))
    assert (status_header["valid"], status_header["skipped_status"]) == (1, 1)

    missing_email = upload(b"Name,Status\nAlice,subscribed\n")
    assert missing_email.status_code == 400
    assert "Email" in missing_email.json()["detail"]


@pytest.mark.parametrize("topic", [",", " , "])
def test_a_digest_to_nobody_is_refused(admin_client, anon_client, sent, topic):
    from app.subscriptions.newsletter_digests import archive_is_public

    window = {"window_start": "2026-12-20", "window_end": "2026-12-26"}
    clerk = staff_client(admin_client, "newsletters.manage", "notices.manage")
    assert clerk.post(f"{BASE}/digests/build", json={**window, "topic": topic}).status_code == 400
    draft = digest(clerk, "notices")
    sent.clear()  # the letter about the clerk's own new account
    assert clerk.put(f"{BASE}/digests/{draft['id']}", json={"topic": topic}).status_code == 400
    sql("UPDATE newsletter_issues SET topic = %s WHERE id = %s", topic, draft["id"])  # one made before
    assert agree(clerk, "POST", f"{BASE}/digests/{draft['id']}/send").status_code == 400
    assert not archive_is_public(topic) and archive_is_public("") and not sent


def test_a_digest_without_readers_is_not_sent(admin_client, sent):
    draft = digest(admin_client, "notices")
    res = agree(admin_client, "POST", f"{BASE}/digests/{draft['id']}/send")
    assert res.status_code == 400 and "No email addresses" in res.json()["detail"]
    assert ok(admin_client.get(f"{BASE}/digests"))["digests"][0]["status"] == "draft"


@pytest.mark.parametrize("change", ["subtitle = 'Changed'", "sections_json = '[]'"])
def test_a_digest_that_changed_after_the_question_is_asked_about_again(admin_client, sent, change):
    subscribe("notices")
    draft = digest(admin_client, "notices", subtitle="First", sections=[{"kind": "note", "heading": "News", "items": [{"title": "Road work"}]}])
    url = f"{BASE}/digests/{draft['id']}/send"
    asked = question(admin_client.post(url))
    sql(f"UPDATE newsletter_issues SET {change} WHERE id = %s", draft["id"])
    again = admin_client.post(url, headers=yes(asked))
    assert question(again)["title"] == asked["title"] and not sent
    ok(admin_client.post(url, headers=yes(question(again))))
    assert len(sent) == 1


def test_a_digest_may_be_for_a_single_day(admin_client):
    assert digest(admin_client, "notices", window_start="2026-12-20", window_end="2026-12-20")["window_end"] == "2026-12-20"
