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
"""The database refuses values and references no screen would write (migration 0010)."""

import pytest
from psycopg import IntegrityError

from app import migrations, tenancy
from app.constraints import CHECKS, REFERENCES
from app.db import pool
from app.startup import bootstrap_tenant_schema
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql

SLUG, SCHEMA = "rules", "tenant_rules"


def _query(statement, *params):
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        found = conn.execute(statement, params)
        return [tuple(row) for row in found.fetchall()] if found.description else []


@pytest.fixture()
def city_without_rules(api_client):
    with pool.connection() as conn:
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    with pytest.MonkeyPatch.context() as older:
        older.setattr(migrations, "MIGRATIONS", tuple(m for m in migrations.MIGRATIONS if m.version < "0010"))
        bootstrap_tenant_schema(SLUG, SCHEMA)


def _constraints():
    return {name for (name,) in _query("SELECT conname FROM pg_constraint WHERE connamespace = %s::regnamespace", SCHEMA)}


def test_rows_that_break_a_rule_stop_the_upgrade_and_are_left_alone(city_without_rules):
    _query("INSERT INTO municipal_bills (reference_number, amount_due_cents) VALUES ('BAD', -5)")
    _query("INSERT INTO complaints (complaint_number, code_section_id) VALUES ('C-1', 999)")
    with pytest.raises(RuntimeError) as stopped:
        bootstrap_tenant_schema(SLUG, SCHEMA)
    assert "amount_due_cents = '-5'" in str(stopped.value)
    assert "code_section_id = 999 names no row of code_sections" in str(stopped.value)
    assert not {c.name for c in CHECKS} & _constraints()
    assert _query("SELECT amount_due_cents FROM municipal_bills") == [(-5,)]

    _query("UPDATE municipal_bills SET amount_due_cents = 5")
    _query("UPDATE complaints SET code_section_id = NULL")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert {c.name for c in CHECKS} | {r.name for r in REFERENCES} <= _constraints()
    with pytest.raises(IntegrityError):
        _query("UPDATE municipal_bills SET payment_status = 'settled'")


def test_a_restore_keeps_references_to_tables_filled_later(admin_client):
    album = sql("INSERT INTO photo_albums (slug, title) VALUES ('a', 'A') RETURNING id")
    photo = sql(
        "INSERT INTO photo_items (album_id, title, alt_text, object_key) VALUES (%s, 'p', 'p', '') RETURNING id", album[0]
    )
    sql("UPDATE photo_albums SET cover_photo_id = %s", photo[0])
    current = download_archive(admin_client)
    ok(restore(admin_client, current), 200)
    assert sql("SELECT cover_photo_id FROM photo_albums") == photo
    ok(admin_client.post("/api/login", json={"username": "admin", "password": "admin"}))  # a restore signs everyone out

    # An archive made before the rule can name a photo that had been deleted.
    stale = [{**row, "cover_photo_id": 999} for row in rows(current, "photo_albums")]
    ok(restore(admin_client, rebuild(current, tables={"photo_albums": stale})), 200)
    assert sql("SELECT cover_photo_id FROM photo_albums") == (None,)


def test_a_restore_of_a_disallowed_value_changes_nothing(admin_client):
    sql("INSERT INTO municipal_bills (reference_number) VALUES ('KEEP')")
    current = download_archive(admin_client)
    bad = [{**row, "payment_status": "settled"} for row in rows(current, "municipal_bills")]
    res = restore(admin_client, rebuild(current, tables={"municipal_bills": bad}))
    assert res.status_code == 400 and "Nothing was restored" in res.text
    assert sql("SELECT payment_status FROM municipal_bills") == ("unpaid",)
