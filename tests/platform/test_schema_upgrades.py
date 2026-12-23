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

"""A database built before the schema was frozen is brought up to date, and so is a new one."""

import pytest

from app import migrations, registry, tenancy
from app.db import pool
from app.site_settings import schema as site_settings_schema
from app.startup import bootstrap_tenant_schema
from tests.support.backup import download_archive, rebuild, restore, rows, without_table
from tests.support.payments import ok, sql

SLUG, SCHEMA = "upgrade", "tenant_upgrade"


def _query(statement, *params):
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        found = conn.execute(statement, params)
        return [tuple(row) for row in found.fetchall()] if found.description else []


def _applied():
    return [version for (version,) in _query("SELECT version FROM schema_migrations ORDER BY version")]


@pytest.fixture()
def older_city(api_client):
    """A city as the release before the baseline left it: the startup tables and no later migration."""
    with pool.connection() as conn:
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    with pytest.MonkeyPatch.context() as older:
        older.setattr(migrations, "MIGRATIONS", tuple(m for m in migrations.MIGRATIONS if m.version < migrations.BASELINE_VERSION))
        bootstrap_tenant_schema(SLUG, SCHEMA)


@pytest.fixture()
def city_with_shared_settings(api_client):
    """A city from before migration 0014, which keeps the site settings in agenda_preferences."""
    with pool.connection() as conn:
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    with pytest.MonkeyPatch.context() as older:
        older.setattr(migrations, "MIGRATIONS", tuple(m for m in migrations.MIGRATIONS if m.version < "0014"))
        bootstrap_tenant_schema(SLUG, SCHEMA)
    _query("DROP TABLE site_settings")


def test_a_new_install_has_every_migration(api_client):
    with pool.connection() as conn:
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    assert applied == {m.version for m in (*migrations.MIGRATIONS, *registry.module_migrations())}


def test_an_older_database_is_upgraded_and_the_startup_sql_then_stops(older_city):
    assert migrations.BASELINE_VERSION not in _applied()
    # Something an older install never got: the startup SQL still adds it on the way to the baseline.
    _query("ALTER TABLE complaints DROP COLUMN upload_token_hash")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _applied() == [m.version for m in (*migrations.MIGRATIONS, *registry.module_migrations())]
    assert _query("SELECT count(upload_token_hash) FROM complaints") == [(0,)]

    # From here on only migrations change tables.
    _query("ALTER TABLE complaints DROP COLUMN upload_token_hash")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert not _query(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = %s AND column_name = 'upload_token_hash'", SCHEMA
    )


def _bill(reference, due, paid=""):
    _query(
        "INSERT INTO municipal_bills (reference_number, amount_due, amount_paid) VALUES (%s, %s, %s)", reference, due, paid
    )


def test_bill_amounts_become_whole_cents(older_city):
    for reference, due, paid in (
        ("A", "$100.00", "$0.00"),
        ("B", "$1,234.50", ""),
        ("C", "85.50", "$.5"),
        ("D", "$50.00 + $100.00 deposit", ""),
        ("E", "", ""),
    ):
        _bill(reference, due, paid)
    _query("UPDATE billing_automation_settings SET flat_fee = '$12.34'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT amount_due_cents, amount_paid_cents FROM municipal_bills ORDER BY reference_number") == [
        (10000, 0), (123450, None), (8550, 50), (15000, None), (None, None),
    ]
    assert _query("SELECT flat_fee_cents FROM billing_automation_settings") == [(1234,)]
    bootstrap_tenant_schema(SLUG, SCHEMA)  # a second start changes nothing
    assert _query("SELECT sum(amount_due_cents) FROM municipal_bills") == [(157000,)]


@pytest.mark.parametrize("amount", ["$10.005", "ten dollars", "Free", "-5", "$1,00", "$50 for 4 hours"])
def test_an_amount_that_cannot_be_read_exactly_stops_the_upgrade(older_city, amount):
    _bill("GOOD", "$1.00")
    _bill("BAD", amount)
    with pytest.raises(RuntimeError, match="BAD|cannot be read exactly"):
        bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT amount_due FROM municipal_bills ORDER BY id") == [("$1.00",), (amount,)]
    assert migrations.BASELINE_VERSION not in _applied()

    _query("UPDATE municipal_bills SET amount_due = '$10.00' WHERE reference_number = 'BAD'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT sum(amount_due_cents) FROM municipal_bills") == [(1100,)]


def _fine(number, amount):
    _query("INSERT INTO complaints (complaint_number, citation_amount) VALUES (%s, %s)", number, amount)


def test_citation_fines_become_whole_cents(older_city):
    for number, amount in (("A", "$1,250.00"), ("B", "75.5"), ("C", ""), ("D", "0")):
        _fine(number, amount)
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT citation_amount_cents FROM complaints ORDER BY complaint_number") == [(125000,), (7550,), (None,), (0,)]


def test_a_fine_that_cannot_be_read_exactly_stops_the_upgrade(older_city):
    _fine("BAD", "50.005")
    with pytest.raises(RuntimeError, match="complaints id .*50.005"):
        bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT citation_amount FROM complaints") == [("50.005",)]


def test_an_archive_with_text_fines_restores_as_cents(admin_client):
    sql("INSERT INTO complaints (complaint_number, citation_amount_cents) VALUES ('C-1', 5000)")
    current = download_archive(admin_client)
    older = rows(current, "complaints")
    for row in older:
        del row["citation_amount_cents"]
        row["citation_amount"] = "$75.50"
    res = restore(admin_client, rebuild(current, tables={"complaints": older}))
    assert res.status_code == 200, res.text
    assert sql("SELECT citation_amount_cents FROM complaints") == (7550,)


def test_an_archive_with_text_amounts_restores_as_cents(admin_client):
    """Archives made before the change hold the amounts as text."""
    made = ok(admin_client.post("/api/payments/bills", json={"payer_name": "Pat", "amount_due": "$1,234.50"}), 201)
    current = download_archive(admin_client)

    def as_before(table):
        found = rows(current, table)
        for row in found:
            for name, old, new in migrations.TEXT_MONEY_COLUMNS:
                if name == table:
                    cents = row.pop(new)
                    row[old] = "" if cents is None else f"${cents / 100:.2f}"
        return found

    sql("DELETE FROM municipal_bills")
    res = restore(admin_client, rebuild(current, tables={t: as_before(t) for t in ("municipal_bills", "billing_automation_settings")}))
    assert res.status_code == 200, res.text
    assert sql("SELECT amount_due_cents, amount_paid_cents FROM municipal_bills WHERE id = %s", made["id"]) == (123450, None)


AGENDA_SETTINGS = {
    "id", "include_item_cover_sheets", "include_page_numbers", "meeting_location", "meeting_time", "other_notes",
    "footer_disclosures", "bodies", "sections", "categories", "posting_notice_hours", "updated_at",
}


def _columns(table):
    return {name for (name,) in _query(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s", SCHEMA, table
    )}


def test_a_new_city_has_its_own_site_settings(api_client):
    sql("UPDATE site_settings SET city_title = 'First city'")
    with pool.connection() as conn:
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT id, city_title, home_hidden_cards FROM site_settings") == [(1, "", [])]
    assert _columns("agenda_preferences") == AGENDA_SETTINGS


def test_site_settings_move_to_their_own_table_once(city_with_shared_settings):
    _query(
        "UPDATE agenda_preferences SET city_title = 'Oakridge', city_name = 'City of Oakridge', "
        "city_timezone = 'America/Denver', city_logo_key = 'logo.png', backup_reminder_days = 9, last_backup_at = '2026-01-02', "
        "alert_enabled = TRUE, home_blog_count = 7, home_hidden_cards = '[\"permits\"]', meeting_location = 'Town Hall'"
    )
    bootstrap_tenant_schema(SLUG, SCHEMA)
    moved = (
        "SELECT city_title, city_name, city_timezone, city_logo_key, backup_reminder_days, last_backup_at IS NOT NULL, "
        "alert_enabled, home_blog_count, home_hidden_cards FROM site_settings"
    )
    kept = ("City of Oakridge", "America/Denver", "logo.png", 9, True, True, 7, ["permits"])
    assert _query(moved) == [("Oakridge", *kept)]
    assert _query("SELECT meeting_location FROM agenda_preferences") == [("Town Hall",)]
    assert _columns("agenda_preferences") == AGENDA_SETTINGS

    _query("UPDATE site_settings SET city_title = 'Renamed'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query(moved) == [("Renamed", *kept)]
    assert _columns("agenda_preferences") == AGENDA_SETTINGS


def test_an_upgrade_that_stopped_half_way_does_not_copy_the_site_settings_again(city_with_shared_settings):
    _query("UPDATE agenda_preferences SET city_title = 'Oakridge'")
    with tenancy.tenant_context(SLUG, SCHEMA):
        site_settings_schema.bootstrap()
    _query("UPDATE site_settings SET city_title = 'Renamed'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT city_title FROM site_settings") == [("Renamed",)]


def test_site_settings_move_from_a_city_older_than_the_baseline(older_city):
    _query("DROP TABLE site_settings")
    _query("ALTER TABLE agenda_preferences DROP COLUMN home_hidden_cards")
    _query("UPDATE agenda_preferences SET city_title = 'Oakridge'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT city_title, home_hidden_cards FROM site_settings") == [("Oakridge", [])]
    assert _columns("agenda_preferences") == AGENDA_SETTINGS


def test_a_card_hidden_before_the_move_also_hides_a_module_split_off_in_the_same_upgrade(city_with_shared_settings):
    _query("UPDATE agenda_preferences SET home_hidden_cards = '[\"calendar\"]'")
    _query("DELETE FROM core_modules WHERE module_id = 'reservations'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT home_hidden_cards FROM site_settings") == [(["calendar", "reservations"],)]


SAVED_SETTINGS = "SELECT city_title, city_name, city_timezone, alert_enabled, home_hidden_cards FROM site_settings"


@pytest.fixture()
def saved_settings(admin_client):
    sql(
        "UPDATE site_settings SET city_title = 'Oakridge', city_name = 'City of Oakridge', "
        "city_timezone = 'America/Denver', alert_enabled = TRUE, home_hidden_cards = '[\"permits\"]'"
    )
    sql("UPDATE agenda_preferences SET meeting_location = 'Town Hall'")
    archive = download_archive(admin_client)
    sql("UPDATE site_settings SET city_title = 'Later', city_name = '', city_timezone = '', alert_enabled = FALSE, home_hidden_cards = '[]'")
    sql("UPDATE agenda_preferences SET meeting_location = ''")
    return archive


def _assert_settings_are_back():
    assert tuple(sql(SAVED_SETTINGS)) == ("Oakridge", "City of Oakridge", "America/Denver", True, ["permits"])
    assert sql("SELECT meeting_location FROM agenda_preferences") == ("Town Hall",)


def test_an_archive_restores_the_site_settings(admin_client, saved_settings):
    res = restore(admin_client, saved_settings)
    assert res.status_code == 200, res.text
    _assert_settings_are_back()


def test_an_archive_from_before_the_move_restores_the_site_settings(admin_client, saved_settings):
    together = [{**rows(saved_settings, "site_settings")[0], **rows(saved_settings, "agenda_preferences")[0]}]
    older = without_table(rebuild(saved_settings, tables={"agenda_preferences": together}), "site_settings")
    res = restore(admin_client, older)
    assert res.status_code == 200, res.text
    _assert_settings_are_back()


def test_the_city_name_on_the_agenda_settings_screen_is_a_site_setting(admin_client):
    ok(admin_client.put("/api/agendas/preferences", json={"city_name": " City of Oakridge ", "meeting_location": "Town Hall"}))
    shown = ok(admin_client.get("/api/agendas/preferences"))
    assert (shown["city_name"], shown["meeting_location"]) == ("City of Oakridge", "Town Hall")
    ok(admin_client.put("/api/agendas/preferences", json={"meeting_location": "Library"}))
    assert sql("SELECT city_name FROM site_settings") == ("City of Oakridge",)
    assert sql("SELECT meeting_location FROM agenda_preferences") == ("Library",)
    assert "city_name" not in ok(admin_client.get("/api/branding"))
