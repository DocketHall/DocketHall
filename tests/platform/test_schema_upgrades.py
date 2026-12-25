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

"""How a city gets its tables: all of them when it is set up, and later only what is new."""
import pytest

from app import migrations, new_city, registry, startup, tenancy, upgrade_check
from app.crypto import decrypt_secret, encrypt_secret
from app.db import pool
from app.migrations import Folded, Migration
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.catalog import read_catalog
from tests.support.payments import ok, sql

SLUG, SCHEMA = "upgrade", "tenant_upgrade"
ALL = [module.id for module in registry.get_all_registered_modules()]


def _query(statement, *params):
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        found = conn.execute(statement, params)
        return [tuple(row) for row in found.fetchall()] if found.description else []


def _start():
    startup.bootstrap_tenant_schema(SLUG, SCHEMA)


def _recorded():
    return {version for (version,) in _query("SELECT version FROM schema_migrations")}


@pytest.fixture()
def city(api_client):
    """A second city, as this version sets it up."""
    sql(f"CREATE SCHEMA {SCHEMA}")
    _start()


def _release(monkeypatch, *shared, **of_modules):
    """The app as it is after a release with these migrations."""
    monkeypatch.setattr(migrations, "MIGRATIONS", (*migrations.MIGRATIONS, *shared))
    for module_id, added in of_modules.items():
        module = registry._REGISTERED[module_id]
        monkeypatch.setattr(module, "migrations", (*module.migrations, added))


def _next_version(module_id=None):
    listed = registry._REGISTERED[module_id].migrations if module_id else migrations.MIGRATIONS
    return f"{len(listed) + 1:04}"


def test_a_new_city_records_its_tables_and_every_migration(city):
    modules = registry.get_all_registered_modules()
    assert _recorded() == {
        "0000", *(f"{m.id}:0000" for m in modules),
        *(m.version for m in (*migrations.MIGRATIONS, *registry.module_migrations())),
    }


def test_a_later_migration_changes_an_existing_city_once(city, monkeypatch):
    _query("INSERT INTO city_notices (title) VALUES ('Kept')")
    shared, of_module = _next_version(), _next_version("communications")
    _release(
        monkeypatch, Migration(shared, "nickname", "ALTER TABLE users ADD COLUMN nickname TEXT NOT NULL DEFAULT 'none'"),
        communications=Migration(of_module, "color", "ALTER TABLE city_notices ADD COLUMN color TEXT NOT NULL DEFAULT 'red'"),
    )
    _start()
    assert {shared, f"communications:{of_module}"} <= _recorded()
    assert _query("SELECT nickname FROM users") == [("none",)]
    assert _query("SELECT title, color FROM city_notices") == [("Kept", "red")]
    _start()  # adding a column twice would fail


@pytest.mark.parametrize(("saved_by", "becomes"), [("", "2028-04-26"), ("clerk", "2027-04-26")])
def test_only_a_compliance_date_nobody_saved_moves_to_2028(city, saved_by, becomes):
    _query("UPDATE pdf_accessibility_settings SET compliance_date = '2027-04-26', updated_by = %s", saved_by)
    _query("DELETE FROM schema_migrations WHERE version = '0012'")
    _start()
    assert _query("SELECT compliance_date::text FROM pdf_accessibility_settings") == [(becomes,)]


def test_secrets_saved_as_they_were_typed_are_encrypted_once(city):
    done = encrypt_secret("already")
    _query("DELETE FROM core_integrations")
    _query(
        "INSERT INTO core_integrations (provider, api_key, config) VALUES "
        "('gmail_smtp', ' typed ', '{\"smtp_port\": 587}'), ('stripe', %s, '{\"webhook_secret\": \"hook\", \"currency\": \"usd\"}'), "
        "('offsite_backup_policy', '', '{\"archive_password\": \"zip\", \"s3_access_key\": \"a name\"}')", done,
    )
    _query("INSERT INTO outbound_webhooks (name, target_url, secret) VALUES ('One', 'https://example.org', 'signed'), ('Two', 'https://example.org', '')")
    _query("INSERT INTO users (username, password_hash, role, totp_secret) VALUES ('typed-code', 'x', 'applicant', 'JBSWY3DPEHPK3PXP')")
    _query("DELETE FROM schema_migrations WHERE version = '0003'")
    _start()
    saved = {provider: (key, config) for provider, key, config in _query("SELECT provider, api_key, config FROM core_integrations")}
    assert saved["stripe"][0] == done and saved["offsite_backup_policy"][0] == ""
    assert saved["gmail_smtp"][1] == {"smtp_port": 587}
    assert saved["stripe"][1]["currency"] == "usd" and saved["offsite_backup_policy"][1]["s3_access_key"] == "a name"
    hooks = dict(_query("SELECT name, secret FROM outbound_webhooks"))
    assert hooks["Two"] == ""
    ((code,),) = _query("SELECT totp_secret FROM users WHERE username = 'typed-code'")
    encrypted = {
        saved["gmail_smtp"][0]: "typed", saved["stripe"][1]["webhook_secret"]: "hook",
        saved["offsite_backup_policy"][1]["archive_password"]: "zip", hooks["One"]: "signed", code: "JBSWY3DPEHPK3PXP",
    }
    assert all(value.startswith("enc:v1:") and decrypt_secret(value) == typed for value, typed in encrypted.items())


def test_a_new_city_gets_later_migrations_too(api_client, monkeypatch):
    _release(monkeypatch, Migration(_next_version(), "nickname", "ALTER TABLE users ADD COLUMN nickname TEXT"))
    sql(f"CREATE SCHEMA {SCHEMA}")
    _start()
    assert _query("SELECT nickname FROM users") == [(None,)]


def test_a_migration_that_fails_changes_nothing(city, monkeypatch):
    before = _recorded()
    first = _next_version()
    _release(
        monkeypatch, Migration(first, "nickname", "ALTER TABLE users ADD COLUMN nickname TEXT"),
        Migration(f"{int(first) + 1:04}", "wrong", "ALTER TABLE no_such_table ADD COLUMN x TEXT"),
    )
    with pytest.raises(Exception, match="no_such_table"):
        _start()
    assert _recorded() == before
    assert not _query("SELECT 1 FROM information_schema.columns WHERE table_schema = %s AND column_name = 'nickname'", SCHEMA)


def test_what_a_city_deletes_does_not_come_back(city):
    first_rows = {
        table: _query(f"SELECT count(*) FROM {table}")[0][0]
        for table in ("users", "agenda_templates", "document_templates", "agenda_preferences", "permit_portal_settings",
                      "site_settings", "billing_automation_settings", "utility_billing_settings", "pdf_accessibility_settings")
    }
    assert first_rows == {**dict.fromkeys(first_rows, 1), "document_templates": 6}
    _query("UPDATE document_templates SET body_template = 'Ours' WHERE name = 'Standard Resolution'")
    _query("DELETE FROM document_templates WHERE name <> 'Standard Resolution'")
    _query("DELETE FROM agenda_templates")
    _query("UPDATE users SET username = 'clerk'")
    _start()
    assert _query("SELECT name, body_template FROM document_templates") == [("Standard Resolution", "Ours")]
    assert _query("SELECT count(*) FROM agenda_templates") == [(0,)]
    assert _query("SELECT username FROM users") == [("clerk",)]


def test_a_module_added_later_gets_its_tables_and_first_rows(api_client):
    modules = registry.get_all_registered_modules()
    sql(f"CREATE SCHEMA {SCHEMA}")
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn, conn.transaction():
        new_city.bring_up_to_date(conn, [m for m in modules if m.id != "agendas"])
    assert "agendas:0000" not in _recorded()
    assert _query("SELECT to_regclass('agendas')") == [(None,)]
    _start()
    assert "agendas:0000" in _recorded()
    assert _query("SELECT count(*) FROM agenda_preferences") == [(1,)]
    assert _query("SELECT count(*) FROM users") == [(1,)]


def test_a_module_that_is_taken_out_keeps_its_tables(city, monkeypatch):
    before = _recorded()
    _query("INSERT INTO photo_albums (slug, title) VALUES ('a', 'A')")
    with monkeypatch.context() as without:
        without.setattr(registry, "_REGISTERED", {k: m for k, m in registry._REGISTERED.items() if k != "gallery"})
        _start()
    _start()
    assert _recorded() == before
    assert _query("SELECT title FROM photo_albums") == [("A",)]


def _made_by_an_earlier_version():
    """A city as it was before its tables were recorded."""
    sql(f"CREATE SCHEMA {SCHEMA}")
    _query("CREATE TABLE users (id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL)")
    _query("INSERT INTO users (username) VALUES ('clerk')")
    _query("CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, name TEXT NOT NULL, applied_at TIMESTAMPTZ DEFAULT now())")
    _query("INSERT INTO schema_migrations (version, name) VALUES ('0014', 'site_settings_leave_agenda_preferences')")
    sql("INSERT INTO platform_tenants (slug, schema_name, display_name, status) VALUES (%s, %s, 'Older', 'active')", SLUG, SCHEMA)


def test_a_database_from_an_earlier_version_is_refused_and_left_alone(api_client, monkeypatch, capsys):
    monkeypatch.setenv("MULTI_TENANT", "true")
    _made_by_an_earlier_version()
    for name in ("open_pool", "bootstrap_tenant_schema"):
        monkeypatch.setattr(startup, name, lambda *_: pytest.fail("The database was about to be changed"))
    monkeypatch.setattr(startup.body_guard, "configure_upload_spool", lambda: None)

    def stored():
        with pool.connection() as conn:
            tables = read_catalog(conn, SCHEMA)
        return tables, _query("SELECT id, username FROM users"), _recorded()

    before = stored()
    with pytest.raises(RuntimeError, match="City upgrade: This database was made by an earlier version"):
        startup.prepare()
    assert stored() == before
    # The check before a deployment says so too.
    assert upgrade_check.main() == upgrade_check.PROBLEMS_FOUND
    assert "made by an earlier version" in capsys.readouterr().err


def test_a_first_city_from_an_earlier_version_is_refused(api_client):
    upgrade_check.refuse_earlier_version()
    sql("DELETE FROM schema_migrations WHERE version = '0000'")
    with pytest.raises(RuntimeError, match="City default: This database was made by an earlier version"):
        upgrade_check.refuse_earlier_version()


def test_an_empty_database_is_not_refused(api_client, monkeypatch):
    sql(f"CREATE SCHEMA {SCHEMA}")
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        assert not migrations.is_from_earlier_version(conn)


@pytest.mark.parametrize("repeats", [True, False])
def test_a_migration_of_data_runs_again_on_an_older_backup(admin_client, monkeypatch, repeats):
    archive = download_archive(admin_client)
    _release(monkeypatch, Migration(
        _next_version(), "rename", "UPDATE site_settings SET city_title = 'Changed by the migration'", repeat_on_restore=repeats,
    ))
    ok(restore(admin_client, archive))
    assert sql("SELECT city_title FROM site_settings") == ("Changed by the migration" if repeats else "",)


def test_a_column_added_since_a_backup_takes_its_default(admin_client):
    sql("INSERT INTO city_notices (title, is_pinned) VALUES ('Kept', TRUE)")
    archive = download_archive(admin_client)
    older = [{column: value for column, value in row.items() if column != "is_pinned"} for row in rows(archive, "city_notices")]
    ok(restore(admin_client, rebuild(archive, tables={"city_notices": older})))
    assert sql("SELECT title, is_pinned FROM city_notices") == ("Kept", False)


def test_a_module_the_backup_does_not_know_starts_as_in_a_new_city(admin_client, monkeypatch):
    with monkeypatch.context() as without:
        without.setattr(registry, "_REGISTERED", {k: m for k, m in registry._REGISTERED.items() if k != "utilities"})
        sql("DELETE FROM schema_migrations WHERE version LIKE 'utilities:%%'")
        archive = download_archive(admin_client)
    sql("UPDATE utility_billing_settings SET utility_name = 'Water works'")
    ok(restore(admin_client, archive))
    assert sql("SELECT id, utility_name = 'Water works' FROM utility_billing_settings") == (1, False)


def _fold(monkeypatch, *shared, **of_modules):
    """The app as it is after these migrations became part of the tables."""
    monkeypatch.setattr(migrations, "FOLDED", (*migrations.FOLDED, *shared))
    for module_id, folded in of_modules.items():
        monkeypatch.setattr(registry._REGISTERED[module_id], "folded", (folded,))


def test_a_city_that_lacks_what_was_folded_is_refused_and_left_alone(city, monkeypatch, capsys):
    monkeypatch.setenv("MULTI_TENANT", "true")
    sql("INSERT INTO platform_tenants (slug, schema_name, display_name, status) VALUES (%s, %s, 'Older', 'active')", SLUG, SCHEMA)
    _fold(monkeypatch, gallery=Folded(("9001", "9002"), "v2.9.0"))
    before = _recorded()
    # One of the two is not enough. The first city has both.
    _query("INSERT INTO schema_migrations (version, name) VALUES ('gallery:9001', 'one')")
    sql("INSERT INTO schema_migrations (version, name) VALUES ('gallery:9001', 'one'), ('gallery:9002', 'two')")
    with pytest.raises(RuntimeError, match=r"City upgrade: This database is too old .* Install release v2\.9\.0 first"):
        upgrade_check.refuse_earlier_version()
    assert upgrade_check.main() == upgrade_check.PROBLEMS_FOUND
    listed = capsys.readouterr().err
    assert "City upgrade: 1 thing(s)" in listed and "v2.9.0" in listed and "City default" not in listed
    with pytest.raises(RuntimeError, match=r"v2\.9\.0"):
        _start()
    assert _recorded() == before | {"gallery:9001"}

    _query("INSERT INTO schema_migrations (version, name) VALUES ('gallery:9002', 'two')")
    upgrade_check.refuse_earlier_version()
    _start()


def test_a_new_city_and_a_module_added_later_have_what_was_folded(api_client, monkeypatch):
    _fold(monkeypatch, Folded(("9001",), "v2.9.0"), gallery=Folded(("9001",), "v3.9.0"))
    sql(f"CREATE SCHEMA {SCHEMA}")
    modules = registry.get_all_registered_modules()
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn, conn.transaction():
        new_city.bring_up_to_date(conn, [m for m in modules if m.id != "gallery"])
    assert "9001" in _recorded() and "gallery:9001" not in _recorded()
    _start()
    assert "gallery:9001" in _recorded()
    _start()


def test_an_archive_that_lacks_what_was_folded_is_refused_and_changes_nothing(admin_client, monkeypatch):
    archive = download_archive(admin_client, include_users=False)  # so that the administrator stays signed in
    sql("UPDATE site_settings SET city_title = 'After the backup'")
    _fold(monkeypatch, gallery=Folded(("9001",), "v2.9.0"))
    res = restore(admin_client, archive)
    assert res.status_code == 400
    assert "Restore it into release v2.9.0 first" in res.json()["detail"]
    assert sql("SELECT city_title FROM site_settings") == ("After the backup",)

    recorded = [*rows(archive, "schema_migrations"), {"version": "gallery:9001", "name": "x", "applied_at": "2027-01-01T00:00:00+00:00"}]
    ok(restore(admin_client, rebuild(archive, tables={"schema_migrations": recorded})))
    # Made before the app had the module: its tables start as in a new city.
    without = [row for row in recorded if not row["version"].startswith("gallery:")]
    ok(restore(admin_client, rebuild(archive, tables={"schema_migrations": without})))
