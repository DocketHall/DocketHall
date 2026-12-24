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

"""The database refuses values and references no screen would write."""

from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql


def test_a_restore_keeps_references_to_tables_filled_later(admin_client):
    album = sql("INSERT INTO photo_albums (slug, title) VALUES ('a', 'A') RETURNING id")
    photo = sql(
        "INSERT INTO photo_items (album_id, title, alt_text, object_key) VALUES (%s, 'p', 'p', '') RETURNING id", album[0]
    )
    sql("UPDATE photo_albums SET cover_photo_id = %s", photo[0])
    current = download_archive(admin_client)
    ok(restore(admin_client, current), 200)
    assert sql("SELECT cover_photo_id FROM photo_albums") == photo


def test_a_restore_of_a_disallowed_value_changes_nothing(admin_client):
    sql("INSERT INTO municipal_bills (reference_number) VALUES ('KEEP')")
    current = download_archive(admin_client)
    bad = [{**row, "payment_status": "settled"} for row in rows(current, "municipal_bills")]
    res = restore(admin_client, rebuild(current, tables={"municipal_bills": bad}))
    assert res.status_code == 400 and "Nothing was restored" in res.text
    assert sql("SELECT payment_status FROM municipal_bills") == ("unpaid",)


def test_a_restore_empties_references_to_a_module_the_backup_does_not_know(admin_client, monkeypatch):
    from app import registry

    sql("INSERT INTO spot_maps (name) VALUES ('Racks')")
    with monkeypatch.context() as without:
        without.setattr(registry, "_REGISTERED", {k: m for k, m in registry._REGISTERED.items() if k != "permits"})
        archive = download_archive(admin_client)
    maps = [{**row, "permit_type_id": 7} for row in rows(archive, "spot_maps")]
    ok(restore(admin_client, rebuild(archive, tables={"spot_maps": maps})))
    assert sql("SELECT name, permit_type_id FROM spot_maps") == ("Racks", None)
