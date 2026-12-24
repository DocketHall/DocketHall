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

"""The site settings are one row in a table of their own, in each city."""
import pytest

from tests.support.backup import download_archive, restore
from tests.support.payments import ok, sql
from tests.support.platform import another_city


def test_a_new_city_has_its_own_site_settings(api_client, monkeypatch):
    sql("UPDATE site_settings SET city_title = 'First city'")
    with another_city(monkeypatch) as (_, schema):
        assert tuple(sql(f"SELECT id, city_title, home_hidden_cards FROM {schema}.site_settings")) == (1, "Oakridge", [])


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


def test_the_city_name_on_the_agenda_settings_screen_is_a_site_setting(admin_client):
    ok(admin_client.put("/api/agendas/preferences", json={"city_name": " City of Oakridge ", "meeting_location": "Town Hall"}))
    shown = ok(admin_client.get("/api/agendas/preferences"))
    assert (shown["city_name"], shown["meeting_location"]) == ("City of Oakridge", "Town Hall")
    ok(admin_client.put("/api/agendas/preferences", json={"meeting_location": "Library"}))
    assert sql("SELECT city_name FROM site_settings") == ("City of Oakridge",)
    assert sql("SELECT meeting_location FROM agenda_preferences") == ("Library",)
    assert "city_name" not in ok(admin_client.get("/api/branding"))
