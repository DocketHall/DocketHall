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

"""Settings."""

from __future__ import annotations

import uuid

import pytest

from tests.support.questions import agree
from tests.support.payments import ok
from tests.support.waiting import blocked_sessions, wait_until


def _ok(res, status=200):
    assert res.status_code == status, res.text
    return res.json()

def _general(client):
    return _ok(client.get("/api/branding"))

@pytest.fixture()
def db(api_client):
    from app.db import pool

    def run(query, params=()):
        with pool.connection() as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else None

    return run

def _staff(admin):
    email = f"n_{uuid.uuid4().hex[:8]}@example.com"
    _ok(admin.post("/api/users", json={"email": email, "username": email, "role": "non_admin_staff", "permissions": ["permits.manage"]}), 201)
    return next(u["id"] for u in admin.get("/api/users").json() if u["email"] == email)

@pytest.fixture()
def smtp(db, monkeypatch):
    """Working email settings, with messages collected instead of sent."""
    from app.messages import mail_server
    from app.credentials.crypto import encrypt_secret

    sent = []
    monkeypatch.setattr(mail_server, "send_smtp_mail", lambda *a, **k: sent.append(a))
    db("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")
    db(
        "INSERT INTO core_integrations (provider, enabled, api_key, project_id) VALUES ('gmail_smtp', TRUE, %s, %s)",
        (encrypt_secret("app-password"), "city@example.com"),
    )
    yield sent
    db("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")

def _conn(db):
    class Conn:
        @staticmethod
        def execute(query, params=()):
            rows = db(query, params)

            class Cur:
                fetchall = staticmethod(lambda: rows)

            return Cur

    return Conn


def test_saving_one_preference_keeps_the_others(admin_client):
    _ok(admin_client.put("/api/branding", json={"city_title": "Testville", "home_heading": "Welcome"}))
    _ok(admin_client.put("/api/branding", json={"home_heading": "Hello"}))
    saved = _general(admin_client)
    assert (saved["city_title"], saved["home_heading"]) == ("Testville", "Hello")
    _ok(admin_client.put("/api/branding", json={"home_heading": ""}))
    assert _general(admin_client)["city_title"] == "Testville"


def test_city_time_zone_is_checked_saved_and_used(admin_client, db):
    from app.values.civic_time import city_timezone
    from app.db import pool

    bad = admin_client.put("/api/branding", json={"city_timezone": "Mars/Olympus"})
    assert bad.status_code == 400
    _ok(admin_client.put("/api/branding", json={"city_timezone": "America/Denver"}))
    assert _general(admin_client)["city_timezone"] == "America/Denver"
    with pool.connection() as conn:
        assert city_timezone(conn).key == "America/Denver"
    _ok(admin_client.put("/api/branding", json={"city_timezone": ""}))
    assert _general(admin_client)["city_timezone_effective"]


def test_microsoft_sign_in_keeps_settings_that_are_not_sent(admin_client):
    _ok(admin_client.put("/api/integrations/o365", json={"allowed_domains": "example.com", "default_role": "read_only"}))
    _ok(admin_client.put("/api/integrations/o365", json={"auto_provision": True}))
    saved = _ok(admin_client.get("/api/integrations/o365"))
    assert (saved["allowed_domains"], saved["default_role"], saved["auto_provision"]) == ("example.com", "read_only", True)
    admin_client.delete("/api/integrations/o365")


def test_custom_mail_vendor_needs_its_own_address(admin_client):
    res = admin_client.put(
        "/api/integrations/print-mail", json={"vendor": "custom_webhook", "enabled": True, "api_key": "k", "from_name": "City"}
    )
    assert res.status_code == 400 and "endpoint URL" in res.json()["detail"]


def test_mail_webhook_secret_can_be_saved_and_is_never_returned(admin_client):
    out = _ok(admin_client.put("/api/integrations/print-mail", json={"vendor": "lob", "webhook_secret": "delivery-secret-value"}))
    assert out["has_webhook_secret"] is True
    assert "delivery-secret-value" not in str(_ok(admin_client.get("/api/integrations/print-mail")))
    _ok(agree(admin_client, "DELETE", "/api/integrations/print-mail"))


def test_feature_toggles_do_not_undo_each_other(admin_client):
    from app import registry

    module = next(m for m in _ok(admin_client.get("/api/modules/admin")) if len(m.get("features") or []) >= 2)
    a, b = (f["key"] for f in module["features"][:2])
    before = {f["key"]: f["enabled"] for f in module["features"]}
    url = f"/api/modules/admin/{module['id']}"
    try:
        _ok(admin_client.patch(url, json={"features": {a: False}}))
        _ok(admin_client.patch(url, json={"features": {b: False}}))
        assert not registry.is_feature_enabled(module["id"], a) and not registry.is_feature_enabled(module["id"], b)
    finally:
        _ok(admin_client.patch(url, json={"features": before}))


def test_feature_toggles_saved_at_the_same_moment_both_survive(admin_client):
    import threading

    from app import registry
    from app.db import pool

    module = next(m for m in _ok(admin_client.get("/api/modules/admin")) if len(m.get("features") or []) >= 2)
    a, b = (f["key"] for f in module["features"][:2])
    before = {f["key"]: f["enabled"] for f in module["features"]}
    url = f"/api/modules/admin/{module['id']}"
    _ok(admin_client.patch(url, json={"features": {a: True, b: True}}))
    results = []
    second = threading.Thread(target=lambda: results.append(admin_client.patch(url, json={"features": {b: False}})))
    try:
        with pool.connection() as conn, conn.transaction():
            conn.execute(
                "UPDATE core_modules SET features = features || jsonb_build_object(%s::text, FALSE) WHERE module_id = %s",
                (a, module["id"]),
            )
            second.start()
            wait_until(lambda: blocked_sessions() or not second.is_alive(), "the second change neither waited nor finished")
        second.join(10)
        _ok(results[0])
        assert not registry.is_feature_enabled(module["id"], a) and not registry.is_feature_enabled(module["id"], b)
    finally:
        _ok(admin_client.patch(url, json={"features": before}))


def test_audit_log_pages_back_to_older_events(admin_client, db):
    tag = uuid.uuid4().hex
    for i in range(5):
        db("INSERT INTO core_audit_log (actor_username, action, target_type, target_id, summary) VALUES ('t', 'test.event', 'test', %s, %s)", (str(i), tag))
    seen, before, more = [], 0, True
    while more:
        page = _ok(admin_client.get(f"/api/audit?q={tag}&limit=2&before_id={before}"))
        seen += [e["target_id"] for e in page["items"]]
        more, before = page["has_more"], page["items"][-1]["id"]
    assert seen == ["4", "3", "2", "1", "0"]


def test_subscriber_list_reports_the_full_count(admin_client, db):
    tag = uuid.uuid4().hex[:8]
    for i in range(3):
        db("INSERT INTO public_subscriptions (email, topic, is_active, token) VALUES (%s, 'agendas', TRUE, %s)", (f"{tag}{i}@example.com", f"{tag}{i}"))
    page = _ok(admin_client.get("/api/subscriptions?limit=2"))
    assert len(page["subscribers"]) == 2 and page["total"] >= 3


def test_disabled_recipient_does_not_block_saving_notifications(admin_client, db):
    url = "/api/integrations/notifications/permits"
    gone, new = _staff(admin_client), _staff(admin_client)
    _ok(admin_client.put(url, json={"rules": {"permits_new": {"user_ids": [gone]}}}))
    db("UPDATE users SET is_active = FALSE WHERE id = %s", (gone,))
    _ok(admin_client.put(url, json={"rules": {"permits_new": {"user_ids": [gone, new]}}}))
    assert _ok(admin_client.get(url))["rules"]["permits_new"]["user_ids"] == [new]
    never = _staff(admin_client)
    db("UPDATE users SET is_active = FALSE WHERE id = %s", (never,))
    assert admin_client.put(url, json={"rules": {"permits_new": {"user_ids": [never]}}}).status_code == 400


def test_digest_says_when_nobody_would_receive_it(admin_client, db, smtp, monkeypatch):
    from app import sla

    alert = {
        "id": "x", "rule_key": "foia", "module_id": "records", "reference": "FOIA-1", "title": "Request", "status": "open",
        "due_date": "2026-01-01", "days_remaining": -3, "severity": "overdue", "link_hash": "#records-repo/foia",
    }
    rule_key = next(iter(sla._load_rules_map(_conn(db))))
    alert["rule_key"] = rule_key
    monkeypatch.setattr(
        sla, "evaluate_sla_alerts",
        lambda *a, **k: {"alerts": [alert], "summary": {"total": 1, "overdue": 1, "warning": 0, "by_rule": {rule_key: 1}}},
    )
    monkeypatch.setattr(sla, "is_module_enabled", lambda *_: True)
    db("UPDATE core_sla_rules SET enabled = TRUE, auto_escalate = TRUE, escalation_email = '' WHERE rule_key = %s", (rule_key,))
    url = "/api/integrations/notifications/sla"
    _ok(admin_client.put(url, json={"rules": {"sla_digest": {"user_ids": []}}}))
    out = sla.run_sla_escalation_digest()
    assert (out["sent"], out["recipient_count"], out["overdue_count"]) == (False, 0, 1)
    _ok(admin_client.put(url, json={"rules": {"sla_digest": {"user_ids": [], "extra_emails": "clerk@example.com"}}}))
    out = sla.run_sla_escalation_digest()
    assert (out["sent"], out["recipient_count"]) == (True, 1)


def test_resolve_all_handles_every_key_it_accepts(admin_client):
    keys = [f"foia-{900000 + i}" for i in range(150)]
    asked = admin_client.post("/api/notifications/resolve-all", json={"item_keys": keys})
    assert asked.status_code == 409 and asked.json()["question"]["title"] == "Resolve 150 action items?"
    res = agree(admin_client, "POST", "/api/notifications/resolve-all", json={"item_keys": keys})
    assert _ok(res)["resolved"] == 150


def test_a_key_that_cannot_be_one_does_not_keep_the_others(admin_client):
    url = "/api/notifications/resolve"
    keys = ["foia-1", "no such key", " ", "permit-unassigned-7"]
    assert _ok(agree(admin_client, "POST", f"{url}-all", json={"item_keys": keys}))["resolved"] == 2
    assert _ok(admin_client.post(f"{url}-all", json={"item_keys": ["no such key"]}))["resolved"] == 0
    assert admin_client.post(url, json={"item_key": "no such key"}).status_code == 400


def test_release_check_is_not_repeated_on_every_poll(monkeypatch):
    from app.setup import updates

    calls = []
    monkeypatch.setattr(updates, "_fetch_github_commits", lambda repo: (calls.append(repo), ([], ""))[1])
    monkeypatch.setattr(updates, "_commits_cache", {})
    updates._cached_github_commits("city/app")
    updates._cached_github_commits("city/app")
    assert calls == ["city/app"]


def test_email_that_cannot_be_saved_is_not_counted_as_queued(smtp, api_client, monkeypatch):
    from app.messages import mail

    def cannot_save(*_, **__):
        raise RuntimeError("cannot save the message")

    monkeypatch.setattr("app.messages.outbox.enqueue", cannot_save)
    assert mail.send_direct_email(["a@example.com"], "Hi", "Body") == 0


def test_a_city_title_once_set_is_not_emptied(admin_client):
    _ok(admin_client.put("/api/branding", json={"city_title": ""}))
    _ok(admin_client.put("/api/branding", json={"city_title": "Testville"}))
    res = admin_client.put("/api/branding", json={"city_title": "  "})
    assert (res.status_code, res.json()["detail"]) == (400, "Enter a City Title. Without one the site is called DocketHall")
    assert _general(admin_client)["city_title"] == "Testville"


def test_an_alert_banner_needs_something_to_say(admin_client):
    message = "Write an alert message, or uncheck Show urgent alert banner on Public Portal"
    for body in ({"alert_enabled": True}, {"alert_enabled": True, "alert_message": " "}):
        res = admin_client.put("/api/branding", json=body)
        assert (res.status_code, res.json()["detail"]) == (400, message), body
    _ok(admin_client.put("/api/branding", json={"alert_message": "Boil water"}))
    _ok(admin_client.put("/api/branding", json={"alert_enabled": True}))
    res = admin_client.put("/api/branding", json={"alert_message": ""})
    assert (res.status_code, res.json()["detail"]) == (400, message)
    _ok(admin_client.put("/api/branding", json={"alert_enabled": False, "alert_message": ""}))


def test_the_city_names_its_own_public_records_law(admin_client, anon_client):
    def law():
        return ok(anon_client.get("/api/branding"))["records_law_name"]

    assert law() == ""
    ok(admin_client.put("/api/branding", json={"records_law_name": "  Open Records Act "}))
    assert law() == "Open Records Act"
    assert admin_client.put("/api/branding", json={"records_law_name": "x" * 101}).status_code == 422
    ok(admin_client.put("/api/branding", json={"records_law_name": ""}))
    assert law() == ""


def test_a_digest_that_fails_halfway_has_sent_nothing_and_can_be_tried_again(admin_client, db, smtp, monkeypatch):
    from app import sla
    from tests.support.outbox import waiting_mail

    rule_key = next(iter(sla._load_rules_map(_conn(db))))
    late = {"rule_key": rule_key, "severity": "overdue", "reference": "P-1", "title": "Deck", "due_date": "2020-01-01", "days_remaining": -5}
    monkeypatch.setattr(sla, "evaluate_sla_alerts", lambda _conn: {"alerts": [late], "summary": {"overdue": 1, "warning": 0}})
    monkeypatch.setattr(sla, "is_module_enabled", lambda *_: True)
    db("UPDATE core_sla_rules SET enabled = TRUE, auto_escalate = TRUE, escalation_email = 'chief@example.com' WHERE rule_key = %s", (rule_key,))

    def waiting():
        return len([subject for _, subject, _ in waiting_mail() if "SLA Escalation" in subject])

    with monkeypatch.context() as failing:
        failing.setattr(sla, "send_notification_email", lambda *_a, **_k: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            sla.run_sla_escalation_digest()
    assert waiting() == 0
    assert sla.run_sla_escalation_digest()["emailed_rules"] == [rule_key]
    assert waiting() == 1


def test_the_mail_settings_are_told_apart_from_those_of_other_services(db):
    from app.db import pool
    from app.integrations import settings_queries

    db("DELETE FROM core_integrations")
    db("INSERT INTO core_integrations (provider, enabled, project_id, last_status) VALUES ('stripe', TRUE, 'other', 'fine')")
    with pool.connection() as conn:
        assert settings_queries.mail_settings_to_test(conn) is None
        settings_queries.save_mail_settings(conn, enabled=True, password="", sender="city@example.com", config={}, username="admin")
        assert settings_queries.mail_settings_to_test(conn)["project_id"] == "city@example.com"
        settings_queries.note_test_email_failed(conn, "refused", "admin")
    assert dict(tuple(row) for row in db("SELECT provider, last_status FROM core_integrations")) == {"stripe": "fine", "gmail_smtp": "refused"}


def test_the_google_key_is_told_apart_from_those_of_other_services(db):
    from app.db import pool
    from app.integrations import settings_queries

    db("DELETE FROM core_integrations")
    db("INSERT INTO core_integrations (provider, api_key) VALUES ('stripe', 'other')")
    with pool.connection() as conn:
        assert settings_queries.google_cloud_key(conn) is settings_queries.google_cloud_settings(conn) is None
