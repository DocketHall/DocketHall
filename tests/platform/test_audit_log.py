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

"""Audit log."""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import psycopg
import pytest
from app import audit as audit_mod
from app.db import pool
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.rows import row


def test_login_records_auth_login_in_audit_log(admin_client):
    audit_res = admin_client.get("/api/audit", params={"target_type": "users", "q": "auth.login"})
    assert audit_res.status_code == 200
    items = audit_res.json().get("items", [])
    assert any(it.get("action") == "auth.login" for it in items)


def test_bills_are_one_category(admin_client):
    for kind in ("municipal_bill", "municipal_bills"):
        audit_mod.record_event("admin", "test.bill", kind, "1", f"Saved as {kind}")
    log = admin_client.get("/api/audit", params={"target_type": "municipal_bills", "q": "test.bill"}).json()
    assert [entry["summary"] for entry in log["items"]] == ["Saved as municipal_bills", "Saved as municipal_bill"]
    assert {entry["target_type"] for entry in log["items"]} == {"municipal_bills"}
    assert log["target_types"].count("municipal_bills") == 1 and "municipal_bill" not in log["target_types"]


def test_an_entry_is_found_by_the_words_the_page_shows(admin_client):
    audit_mod.record_event("", "permits.contractor_coi_upload", "municipal_bill", "77", "Certificate for Oak Builders")
    audit_mod.record_event("clerk", "permits.contractor", "permits", "78", "Something else")
    for typed in ("Permits Contractor Coi Upload", "contractor_coi_upload", "Bills & Payments coi", "municipal_bills 77 coi", "builders system coi"):
        found = admin_client.get("/api/audit", params={"q": typed}).json()["items"]
        assert [entry["target_id"] for entry in found] == ["77"], typed
        with pool.connection() as conn:
            assert [r["target_id"] for r in audit_mod.find_entries(conn, typed, 20)] == ["77"], typed
    assert admin_client.get("/api/audit", params={"q": "contractor%upload"}).json()["items"] == []


def test_older_entries_continue_a_list(admin_client):
    for number in range(3):
        audit_mod.record_event("clerk", "test.page", "permits", number, "page")

    def page(**params):
        return admin_client.get("/api/audit", params={"q": "test.page", **params}).json()

    newest = page(limit=2)
    assert ([entry["target_id"] for entry in newest["items"]], newest["has_more"]) == (["2", "1"], True)
    rest = page(limit=2, before_id=newest["items"][-1]["id"])
    assert ([entry["target_id"] for entry in rest["items"]], rest["has_more"]) == (["0"], False)


@pytest.fixture()
def no_entries_can_be_saved(api_client):
    sql("CREATE FUNCTION refuse_entry() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'the audit log is full'; END $$")
    sql("CREATE TRIGGER refuse_entry BEFORE INSERT ON core_audit_log FOR EACH ROW EXECUTE FUNCTION refuse_entry()")
    yield
    sql("DROP TRIGGER refuse_entry ON core_audit_log")
    sql("DROP FUNCTION refuse_entry()")


def test_a_change_that_cannot_be_recorded_is_not_made(admin_client, request):
    faq = ok(agree(admin_client, "POST", "/api/directory/faqs", json={"question": "Where is City Hall?", "answer": "On Main Street."}), 201)["id"]
    request.getfixturevalue("no_entries_can_be_saved")
    with pytest.raises(psycopg.errors.RaiseException):
        admin_client.patch(f"/api/directory/faqs/{faq}", json={"answer": "It moved."})
    with pytest.raises(psycopg.errors.RaiseException):
        agree(admin_client, "DELETE", f"/api/directory/faqs/{faq}")
    assert sql("SELECT answer FROM city_faqs WHERE id = %s", faq) == ("On Main Street.",)


def test_something_that_already_happened_is_not_reported_as_failed(no_entries_can_be_saved, caplog):
    audit_mod.record_event("admin", "test.sent", "mail", "1", "Sent")
    assert "Could not record test.sent in the audit log" in caplog.text


class AuditLogTests(unittest.TestCase):
    def test_short_calls_still_give_a_readable_entry(self):
        conn = MagicMock()
        for given, saved in (
            (("integrations.webhook_create", "Created webhook My Hook"), ("integrations", "", "Created webhook My Hook")),
            (("backup.imported", "backup", "archive", "Restored backup"), ("backup", "archive", "Restored backup")),
            (("system.ping", "health_check"), ("health_check", "", "")),
        ):
            audit_mod.record_audit("admin", *given, conn=conn)
            self.assertEqual(conn.execute.call_args.args[1], ("admin", given[0], *saved))

    def test_integrations_backup_and_subscriptions_emit_audit_events(self):
        from app import subscriptions
        from app.backup import archive
        from app.db import pool
        from app.integrations import google_cloud, print_mail, smtp_settings

        class _SimpleConn:
            def __init__(self, row=None):
                self._row = row

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = self._row
                return res

        @contextmanager
        def _pool_of(conn):
            yield conn

        audit_calls = []
        removals = (
            (google_cloud, google_cloud.delete_google_cloud_config),
            (smtp_settings, smtp_settings.delete_email_config),
            (print_mail, print_mail.delete_print_mail_config),
        )
        with patch.object(pool, "connection", side_effect=lambda: _pool_of(_SimpleConn(None))):
            for module, remove in removals:
                with patch.object(module, "require_not_demo_mode"), patch.object(
                    module, "record_audit", side_effect=lambda *a, **kw: audit_calls.append(a)
                ):
                    remove({"username": "admin"})
        actions = [c[1] for c in audit_calls]
        self.assertEqual(
            actions,
            [
                "integrations.google_cloud_deleted",
                "integrations.email_deleted",
                "integrations.print_mail_deleted",
            ],
        )

        backup_audits = []
        with patch.object(archive, "require_not_demo_mode"), patch.object(
            archive.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn(row(backup_reminder_days=7, last_backup_at=None)))
        ), patch.object(archive, "record_audit", side_effect=lambda *a, **kw: backup_audits.append(a)):
            archive.update_backup_settings(archive.BackupSettingsIn(reminder_days=7), {"username": "admin"})
        self.assertEqual(len(backup_audits), 1)
        self.assertEqual(backup_audits[0][1], "backup.settings_updated")

        sub_audits = []
        with patch.object(subscriptions, "require_not_demo_mode"), patch.object(
            subscriptions.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn(row(id=4, email="a@example.com", topic="agendas")))
        ), patch.object(subscriptions, "record_audit", side_effect=lambda *a, **kw: sub_audits.append(a)):
            subscriptions.delete_subscriber(4, {"username": "clerk"})
        self.assertEqual(len(sub_audits), 1)
        self.assertEqual(sub_audits[0][1], "subscription.deleted")


def test_an_old_entry_with_a_description_for_a_category_is_filed_under_its_action(admin_client):
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO core_audit_log (actor_username, action, target_type) VALUES ('admin', 'ai.configure', %s)",
            ("Configured the assistant (cap=$1.00/day)",),
        )
    res = admin_client.get("/api/audit", params={"target_type": "ai"}).json()
    assert [(i["target_type"], i["summary"]) for i in res["items"]] == [("ai", "Configured the assistant (cap=$1.00/day)")]
    assert not [t for t in res["target_types"] if "Configured" in t]


def test_an_entry_about_nothing_in_particular_adds_no_category(admin_client):
    with pool.connection() as conn:
        conn.execute("INSERT INTO core_audit_log (actor_username, action, target_type) VALUES ('admin', 'test.plain', '')")
    types = admin_client.get("/api/audit").json()["target_types"]
    assert types and "" not in types


def test_stripe_is_only_asked_about_a_stripe_key_it_has_not_confirmed(api_client, monkeypatch):
    from app.payments import stripe_key

    asked: list[str] = []
    monkeypatch.setattr(stripe_key, "account_status", lambda key: asked.append(key) or "Validated")
    with pool.connection() as conn:
        conn.execute("INSERT INTO core_integrations (provider, enabled, validated_at) VALUES ('stripe', TRUE, now())")
        conn.execute("INSERT INTO core_integrations (provider, enabled) VALUES ('gmail_smtp', TRUE)")
    assert stripe_key.confirm_saved_key("sk_test_saved") is True
    assert asked == []
